import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';

import '../../../core/api/fast_api_client.dart';
import '../data/live_camera_api.dart';
import '../data/live_question_models.dart';
import '../data/proactive_observation_service.dart';
import '../domain/live_connection_recovery.dart';

export '../data/proactive_observation_service.dart'
    show ProactiveObservationHandler;

const liveCameraCaptureWidth = 1920;
const liveCameraCaptureHeight = 1080;
const liveCameraCaptureFps = 20;
const liveCameraFallbackWidth = 1280;
const liveCameraFallbackHeight = 720;
const liveCameraFallbackFps = 20;
const liveCameraMinBitrateBps = 1000000;
const liveCameraStartBitrateBps = 4500000;
const liveCameraMaxBitrateBps = 6000000;
const liveCameraDegradationPreference = RTCDegradationPreference.BALANCED;
const liveCameraMediaFlowTimeout = Duration(seconds: 6);
const liveCameraConnectionRecoveryWindow = Duration(seconds: 10);
const liveCameraTerminalReconnectDeadline = Duration(seconds: 30);
const liveCameraPendingQuestionWindow = Duration(seconds: 35);

enum LiveMediaFlowAction { wait, streaming, fallback720p, fail }

LiveMediaFlowAction evaluateLiveMediaFlow({
  required int? bytesSent,
  required int? framesEncoded,
  required bool timedOut,
  required bool fallbackAttempted,
}) {
  if ((bytesSent ?? 0) > 0 || (framesEncoded ?? 0) > 0) {
    return LiveMediaFlowAction.streaming;
  }
  if (!timedOut) return LiveMediaFlowAction.wait;
  return fallbackAttempted
      ? LiveMediaFlowAction.fail
      : LiveMediaFlowAction.fallback720p;
}

int? negotiatedH264LevelIdc(String sdp) {
  final h264Payloads = <String>{};
  var inVideo = false;
  for (final rawLine in sdp.split(RegExp(r'\r?\n'))) {
    final line = rawLine.trim();
    if (line.startsWith('m=')) {
      inVideo = line.startsWith('m=video ');
      continue;
    }
    if (!inVideo) continue;
    final codecMatch = RegExp(
      r'^a=rtpmap:(\d+)\s+H264/90000$',
      caseSensitive: false,
    ).firstMatch(line);
    if (codecMatch != null) h264Payloads.add(codecMatch.group(1)!);
  }
  for (final rawLine in sdp.split(RegExp(r'\r?\n'))) {
    final match = RegExp(r'^a=fmtp:(\d+)\s+(.+)$').firstMatch(rawLine.trim());
    if (match == null || !h264Payloads.contains(match.group(1))) continue;
    final profileMatch = RegExp(
      r'(?:^|;)\s*profile-level-id=([0-9a-fA-F]{6})(?:;|$)',
    ).firstMatch(match.group(2)!);
    final profileLevelId = profileMatch?.group(1);
    if (profileLevelId == null) continue;
    return int.tryParse(profileLevelId.substring(4), radix: 16);
  }
  return null;
}

String tuneLiveCameraOfferSdp(String sdp) {
  final newline = sdp.contains('\r\n') ? '\r\n' : '\n';
  final lines = sdp.split(RegExp(r'\r?\n'));
  final h264Payloads = <String>{};
  var inVideo = false;

  for (final line in lines) {
    if (line.startsWith('m=')) {
      inVideo = line.startsWith('m=video ');
      continue;
    }
    if (!inVideo) continue;
    final match = RegExp(
      r'^a=rtpmap:(\d+)\s+H264/90000$',
      caseSensitive: false,
    ).firstMatch(line);
    if (match != null) h264Payloads.add(match.group(1)!);
  }

  if (h264Payloads.isEmpty) return sdp;

  const bitrateParameters = <String, String>{
    'x-google-start-bitrate': '${liveCameraStartBitrateBps ~/ 1000}',
    'x-google-min-bitrate': '${liveCameraMinBitrateBps ~/ 1000}',
    'x-google-max-bitrate': '${liveCameraMaxBitrateBps ~/ 1000}',
  };
  final updatedPayloads = <String>{};
  for (var index = 0; index < lines.length; index += 1) {
    final match = RegExp(r'^a=fmtp:(\d+)\s+(.+)$').firstMatch(lines[index]);
    if (match == null || !h264Payloads.contains(match.group(1))) continue;
    final payload = match.group(1)!;
    final parameters = <String, String>{};
    for (final value in match.group(2)!.split(';')) {
      final parts = value.trim().split('=');
      if (parts.length == 2) parameters[parts[0]] = parts[1];
    }
    parameters.addAll(bitrateParameters);
    lines[index] =
        'a=fmtp:$payload ${parameters.entries.map((entry) => '${entry.key}=${entry.value}').join(';')}';
    updatedPayloads.add(payload);
  }

  final videoEnd = lines.indexWhere(
    (line) => line.startsWith('m=') && !line.startsWith('m=video '),
    lines.indexWhere((line) => line.startsWith('m=video ')) + 1,
  );
  final insertAt = videoEnd == -1 ? lines.length : videoEnd;
  for (final payload in h264Payloads.difference(updatedPayloads)) {
    lines.insert(
      insertAt,
      'a=fmtp:$payload ${bitrateParameters.entries.map((entry) => '${entry.key}=${entry.value}').join(';')}',
    );
  }
  return lines.join(newline);
}

const liveCameraMediaConstraints = <String, dynamic>{
  'audio': false,
  'video': <String, dynamic>{
    'facingMode': 'environment',
    // flutter_webrtc on Darwin accepts direct numeric constraints. Numeric
    // values nested under `ideal` are ignored by the native plugin.
    'width': liveCameraCaptureWidth,
    'height': liveCameraCaptureHeight,
    'frameRate': liveCameraCaptureFps,
  },
};

const liveCameraFallbackMediaConstraints = <String, dynamic>{
  'audio': false,
  'video': <String, dynamic>{
    'facingMode': 'environment',
    'width': liveCameraFallbackWidth,
    'height': liveCameraFallbackHeight,
    'frameRate': liveCameraFallbackFps,
  },
};

typedef CameraModeSetter = Future<void> Function(MediaStreamTrack track);

Future<bool> configureLiveCameraCaptureTrack(
  MediaStreamTrack track, {
  CameraModeSetter? focusModeSetter,
  CameraModeSetter? exposureModeSetter,
}) async {
  var configured = true;
  try {
    await (focusModeSetter ??
        (track) => Helper.setFocusMode(track, CameraFocusMode.auto))(track);
  } catch (_) {
    configured = false;
  }
  try {
    await (exposureModeSetter ??
        (track) =>
            Helper.setExposureMode(track, CameraExposureMode.auto))(track);
  } catch (_) {
    configured = false;
  }
  return configured;
}

enum LiveCameraState {
  idle,
  starting,
  connecting,
  transportConnected,
  reconnecting,
  fallingBack,
  streaming,
  stopping,
  error,
}

abstract class LiveCameraController implements Listenable {
  LiveCameraState get state;
  String? get errorCode;
  RTCVideoRenderer? get renderer;
  bool get hasPreview;
  bool get canStart;
  bool get canStop;
  bool get canAskQuestion;
  bool get questionLoading;
  LiveQuestionResponse? get questionResponse;
  String? get questionErrorCode;
  bool get proactiveObservationsEnabled;
  bool get proactiveObservationsActive;
  String? get proactiveObservationsErrorCode;

  Future<void> initialize();
  Future<void> start();
  Future<void> stop();
  Future<void> askQuestion(String question, String language);
  Future<void> setProactiveObservationsEnabled(bool enabled);
  void setProactiveObservationListener(ProactiveObservationHandler? listener);
  void clearQuestion();
  Future<void> shutdown();
}

class LiveCameraViewModel extends ChangeNotifier
    with WidgetsBindingObserver
    implements LiveCameraController {
  LiveCameraViewModel({
    required this.backendAddressProvider,
    Duration recoveryWindow = liveCameraConnectionRecoveryWindow,
    RecoveryTimerFactory? recoveryTimerFactory,
  }) : _recovery = LiveConnectionRecoveryCoordinator(
         window: recoveryWindow,
         timerFactory: recoveryTimerFactory,
       ),
       _terminalReconnect = LiveTerminalReconnectBudget();

  final String Function() backendAddressProvider;
  final RTCVideoRenderer _renderer = RTCVideoRenderer();
  final LiveConnectionRecoveryCoordinator _recovery;
  final LiveTerminalReconnectBudget _terminalReconnect;

  LiveCameraState _state = LiveCameraState.idle;
  String? _errorCode;
  MediaStream? _stream;
  RTCPeerConnection? _peerConnection;
  RTCRtpSender? _videoSender;
  Timer? _telemetryTimer;
  Timer? _mediaFlowTimer;
  final Stopwatch _telemetryClock = Stopwatch()..start();
  int? _telemetryPreviousBytes;
  int? _telemetryPreviousSampledAtMs;
  int? _telemetryPreviousFramesEncoded;
  double? _telemetryPreviousQpSum;
  double? _telemetryPreviousTotalEncodeTime;
  String? _selectedCandidatePairId;
  int _candidatePairSequence = 0;
  String? _localCandidateType;
  String? _remoteCandidateType;
  String? _transportProtocol;
  String? _connectionStateDiagnostic;
  String? _iceConnectionStateDiagnostic;
  Map<String, dynamic> _captureSettings = const {};
  bool _continuousCameraAdjustments = false;
  bool _mediaObserved = false;
  bool _fallbackAttempted = false;
  LiveCameraApi? _api;
  LiveSession? _session;
  Future<void>? _starting;
  Future<void>? _stopping;
  Future<void>? _terminalReconnectOperation;
  bool _questionLoading = false;
  LiveQuestionResponse? _questionResponse;
  String? _questionErrorCode;
  bool _questionRequestInFlight = false;
  _PendingLiveQuestion? _pendingQuestion;
  Timer? _pendingQuestionTimer;
  bool _rendererInitialized = false;
  bool _disposed = false;
  int _generation = 0;
  int _questionGeneration = 0;
  int _observationGeneration = 0;
  bool _proactiveObservationsEnabled = false;
  bool _proactiveObservationsActive = false;
  String? _proactiveObservationsErrorCode;
  ProactiveObservationHandler? _proactiveObservationListener;
  ProactiveObservationService? _proactiveObservationService;

  @override
  LiveCameraState get state => _state;

  @override
  String? get errorCode => _errorCode;

  @override
  RTCVideoRenderer get renderer => _renderer;

  @override
  bool get hasPreview => _stream != null;

  @override
  bool get canStart =>
      _state == LiveCameraState.idle || _state == LiveCameraState.error;

  @override
  bool get canStop =>
      _state == LiveCameraState.starting ||
      _state == LiveCameraState.connecting ||
      _state == LiveCameraState.transportConnected ||
      _state == LiveCameraState.reconnecting ||
      _state == LiveCameraState.fallingBack ||
      _state == LiveCameraState.streaming;

  @override
  bool get canAskQuestion =>
      ((_state == LiveCameraState.streaming &&
              _session != null &&
              _api != null) ||
          _state == LiveCameraState.reconnecting) &&
      !_questionLoading &&
      _pendingQuestion == null;

  @override
  bool get questionLoading => _questionLoading;

  @override
  LiveQuestionResponse? get questionResponse => _questionResponse;

  @override
  String? get questionErrorCode => _questionErrorCode;

  @override
  bool get proactiveObservationsEnabled => _proactiveObservationsEnabled;

  @override
  bool get proactiveObservationsActive => _proactiveObservationsActive;

  @override
  String? get proactiveObservationsErrorCode => _proactiveObservationsErrorCode;

  @override
  Future<void> initialize() async {
    if (_rendererInitialized || _disposed) return;
    WidgetsBinding.instance.addObserver(this);
    try {
      await _renderer.initialize();
      _rendererInitialized = true;
    } catch (_) {
      _setError('camera_unavailable');
    }
  }

  @override
  Future<void> start() {
    if (!canStart || _disposed) return Future.value();
    final current = _starting;
    if (current != null) return current;
    final operation = _start();
    _starting = operation;
    return operation.whenComplete(() {
      if (identical(_starting, operation)) _starting = null;
    });
  }

  Future<void> _start() async {
    final generation = ++_generation;
    _terminalReconnect.resetForUserStart();
    _terminalReconnectOperation = null;
    _invalidateQuestion();
    _errorCode = null;
    _setState(LiveCameraState.starting);

    try {
      await initialize();
      _ensureActive(generation);
      if (!_rendererInitialized) {
        throw const _LiveCameraFailure('camera_unavailable');
      }

      final api = LiveCameraApi(baseUrl: backendAddressProvider());
      _api = api;

      final stream = await navigator.mediaDevices.getUserMedia(
        liveCameraMediaConstraints,
      );
      _stream = stream;
      _ensureActive(generation);
      final videoTracks = stream.getVideoTracks();
      if (videoTracks.isNotEmpty) {
        final captureTrack = videoTracks.first;
        _continuousCameraAdjustments = await configureLiveCameraCaptureTrack(
          captureTrack,
        );
        _captureSettings = captureTrack.getSettings();
      }
      _renderer.srcObject = stream;
      _notify();

      await _negotiateFreshPeer(api, stream, generation);
    } on _OperationCancelled {
      await _releaseResources();
    } on ApiException catch (error) {
      await _fail(generation, error.code);
    } on TimeoutException {
      await _fail(generation, 'timeout');
    } on _LiveCameraFailure catch (error) {
      await _fail(generation, error.code);
    } catch (error) {
      final value = error.toString().toLowerCase();
      final code =
          value.contains('permission') ||
              value.contains('notallowed') ||
              value.contains('not allowed')
          ? 'camera_permission_denied'
          : value.contains('camera') || value.contains('device')
          ? 'camera_unavailable'
          : 'webrtc_failed';
      await _fail(generation, code);
    }
  }

  Future<void> _negotiateFreshPeer(
    LiveCameraApi api,
    MediaStream stream,
    int generation, {
    String? replacesSessionId,
  }) async {
    _mediaObserved = false;
    _fallbackAttempted = false;
    final peerConnection = await createPeerConnection({
      'iceServers': <Map<String, dynamic>>[],
      'sdpSemantics': 'unified-plan',
    });
    _peerConnection = peerConnection;
    _ensureActive(generation);
    _configurePeerCallbacks(peerConnection, generation);

    for (final track in stream.getVideoTracks()) {
      final sender = await peerConnection.addTrack(track, stream);
      _videoSender = sender;
      await _configureVideoSender(sender);
      _ensureActive(generation);
    }

    final session = await api.createSession(
      replacesSessionId: replacesSessionId,
    );
    _session = session;
    _ensureActive(generation);

    final iceComplete = Completer<void>();
    peerConnection.onIceGatheringState = (iceState) {
      if (iceState == RTCIceGatheringState.RTCIceGatheringStateComplete &&
          !iceComplete.isCompleted) {
        iceComplete.complete();
      }
    };

    final offer = await peerConnection.createOffer({
      'offerToReceiveAudio': false,
      'offerToReceiveVideo': false,
    });
    final tunedOffer = RTCSessionDescription(
      tuneLiveCameraOfferSdp(offer.sdp ?? ''),
      offer.type,
    );
    await peerConnection.setLocalDescription(tunedOffer);
    if (peerConnection.iceGatheringState ==
            RTCIceGatheringState.RTCIceGatheringStateComplete &&
        !iceComplete.isCompleted) {
      iceComplete.complete();
    }
    await iceComplete.future.timeout(const Duration(seconds: 10));
    _ensureActive(generation);

    final localDescription = await peerConnection.getLocalDescription();
    final localSdp = localDescription?.sdp;
    final localType = localDescription?.type;
    if (localSdp == null ||
        localSdp.isEmpty ||
        localType == null ||
        localType.isEmpty) {
      throw const _LiveCameraFailure('invalid_response');
    }

    _setState(
      replacesSessionId == null
          ? LiveCameraState.connecting
          : LiveCameraState.reconnecting,
    );
    final answer = await api.submitOffer(
      session: session,
      sdp: localSdp,
      type: localType,
    );
    _ensureActive(generation);
    await peerConnection.setRemoteDescription(
      RTCSessionDescription(answer.sdp, answer.type),
    );
    _ensureActive(generation);
    final negotiatedH264Level = negotiatedH264LevelIdc(answer.sdp);
    final videoSender = _videoSender;
    if (videoSender != null) await _configureVideoSender(videoSender);
    _ensureActive(generation);
    _startTransportTelemetry(api, session, peerConnection, generation);
    if (_proactiveObservationsEnabled) {
      unawaited(_startProactiveObservations(api, session, generation));
    }
    if (peerConnection.connectionState ==
        RTCPeerConnectionState.RTCPeerConnectionStateConnected) {
      _handleTransportConnected(generation);
    }
    if (negotiatedH264Level != null && negotiatedH264Level < 0x28) {
      await _attempt720pFallback(generation);
    }
  }

  Future<void> _configureVideoSender(RTCRtpSender sender) async {
    final parameters = sender.parameters;
    parameters.degradationPreference = liveCameraDegradationPreference;
    final encodings = parameters.encodings;
    if (encodings != null) {
      for (final encoding in encodings) {
        encoding.maxBitrate = liveCameraMaxBitrateBps;
        encoding.minBitrate = liveCameraMinBitrateBps;
        encoding.maxFramerate = liveCameraCaptureFps;
        encoding.scaleResolutionDownBy = 1.0;
        encoding.priority = RTCPriorityType.high;
        encoding.networkPriority = RTCPriorityType.high;
      }
    }
    final configured = await sender.setParameters(parameters);
    if (!configured) throw const _LiveCameraFailure('webrtc_failed');
  }

  void _startTransportTelemetry(
    LiveCameraApi api,
    LiveSession session,
    RTCPeerConnection peerConnection,
    int generation,
  ) {
    _telemetryTimer?.cancel();
    _telemetryPreviousBytes = null;
    _telemetryPreviousSampledAtMs = null;
    _telemetryPreviousFramesEncoded = null;
    _telemetryPreviousQpSum = null;
    _telemetryPreviousTotalEncodeTime = null;
    unawaited(
      Future<void>.delayed(const Duration(seconds: 1)).then((_) async {
        await _reportTransportTelemetry(
          api,
          session,
          peerConnection,
          generation,
        );
      }),
    );
    _telemetryTimer = Timer.periodic(const Duration(seconds: 3), (_) {
      unawaited(
        _reportTransportTelemetry(api, session, peerConnection, generation),
      );
    });
  }

  Future<void> _reportTransportTelemetry(
    LiveCameraApi api,
    LiveSession session,
    RTCPeerConnection peerConnection,
    int generation,
  ) async {
    if (_disposed || generation != _generation || _session != session) return;
    try {
      final reports = await peerConnection.getStats();
      StatsReport? outbound;
      StatsReport? remoteInbound;
      StatsReport? selectedCandidatePair;
      for (final report in reports) {
        final values = report.values;
        final kind = values['kind'] ?? values['mediaType'];
        if (report.type == 'outbound-rtp' && kind == 'video') {
          outbound = report;
        } else if (report.type == 'remote-inbound-rtp' && kind == 'video') {
          remoteInbound = report;
        } else if (report.type == 'candidate-pair' &&
            values['state'] == 'succeeded' &&
            (values['nominated'] == true || values['selected'] == true)) {
          selectedCandidatePair = report;
        }
      }
      if (selectedCandidatePair != null &&
          selectedCandidatePair.id != _selectedCandidatePairId) {
        _selectedCandidatePairId = selectedCandidatePair.id;
        _candidatePairSequence += 1;
        final localCandidateId = selectedCandidatePair
            .values['localCandidateId']
            ?.toString();
        final remoteCandidateId = selectedCandidatePair
            .values['remoteCandidateId']
            ?.toString();
        StatsReport? localCandidate;
        StatsReport? remoteCandidate;
        for (final report in reports) {
          if (report.id == localCandidateId) localCandidate = report;
          if (report.id == remoteCandidateId) remoteCandidate = report;
        }
        _localCandidateType = localCandidate?.values['candidateType']
            ?.toString();
        _remoteCandidateType = remoteCandidate?.values['candidateType']
            ?.toString();
        _transportProtocol =
            selectedCandidatePair.values['protocol']?.toString() ??
            localCandidate?.values['protocol']?.toString();
      }
      if (outbound == null) return;

      final values = outbound.values;
      final bytesSent = _statInt(values['bytesSent']);
      final framesEncoded = _statInt(values['framesEncoded']);
      final qpSum = _statDouble(values['qpSum']);
      final totalEncodeTime = _statDouble(values['totalEncodeTime']);
      final sampledAtMs = _telemetryClock.elapsedMilliseconds;
      int? mediaBitrateBps;
      double? averageEncoderQp;
      double? averageEncodeTimeMs;
      if (bytesSent != null &&
          _telemetryPreviousBytes != null &&
          _telemetryPreviousSampledAtMs != null &&
          bytesSent >= _telemetryPreviousBytes! &&
          sampledAtMs > _telemetryPreviousSampledAtMs!) {
        mediaBitrateBps =
            ((bytesSent - _telemetryPreviousBytes!) *
                    8000 /
                    (sampledAtMs - _telemetryPreviousSampledAtMs!))
                .round();
      }
      if (bytesSent != null) {
        _telemetryPreviousBytes = bytesSent;
        _telemetryPreviousSampledAtMs = sampledAtMs;
      }
      if (framesEncoded != null &&
          qpSum != null &&
          _telemetryPreviousFramesEncoded != null &&
          _telemetryPreviousQpSum != null &&
          framesEncoded > _telemetryPreviousFramesEncoded!) {
        averageEncoderQp =
            (qpSum - _telemetryPreviousQpSum!) /
            (framesEncoded - _telemetryPreviousFramesEncoded!);
      }
      if (framesEncoded != null &&
          totalEncodeTime != null &&
          _telemetryPreviousFramesEncoded != null &&
          _telemetryPreviousTotalEncodeTime != null &&
          framesEncoded > _telemetryPreviousFramesEncoded!) {
        averageEncodeTimeMs =
            (totalEncodeTime - _telemetryPreviousTotalEncodeTime!) *
            1000.0 /
            (framesEncoded - _telemetryPreviousFramesEncoded!);
      }
      if (framesEncoded != null) {
        _telemetryPreviousFramesEncoded = framesEncoded;
      }
      if (qpSum != null) _telemetryPreviousQpSum = qpSum;
      if (totalEncodeTime != null) {
        _telemetryPreviousTotalEncodeTime = totalEncodeTime;
      }
      if (evaluateLiveMediaFlow(
            bytesSent: bytesSent,
            framesEncoded: framesEncoded,
            timedOut: false,
            fallbackAttempted: _fallbackAttempted,
          ) ==
          LiveMediaFlowAction.streaming) {
        _markMediaFlowing(generation);
      }

      String? codec;
      final codecId = values['codecId'];
      if (codecId != null) {
        for (final report in reports) {
          if (report.id == codecId && report.type == 'codec') {
            codec = report.values['mimeType']?.toString();
            break;
          }
        }
      }
      final fractionLost = _statDouble(remoteInbound?.values['fractionLost']);
      final packetsLost = _statInt(remoteInbound?.values['packetsLost']);
      final roundTripSeconds = _statDouble(
        remoteInbound?.values['roundTripTime'] ??
            selectedCandidatePair?.values['currentRoundTripTime'],
      );
      await api.reportProducerTelemetry(
        session: session,
        telemetry: LiveProducerTelemetry(
          mediaBitrateBps: mediaBitrateBps,
          availableOutgoingBitrateBps: _statInt(
            selectedCandidatePair?.values['availableOutgoingBitrate'],
          ),
          targetEncoderBitrateBps: _statInt(
            values['targetBitrate'] ?? values['targetEncoderBitrate'],
          ),
          encoderFps: _statDouble(values['framesPerSecond']),
          captureWidth: _settingInt('width'),
          captureHeight: _settingInt('height'),
          captureFps: _settingDouble('frameRate'),
          cameraFocusMode: _continuousCameraAdjustments
              ? 'continuous_auto'
              : 'plugin_default',
          cameraExposureMode: _continuousCameraAdjustments
              ? 'continuous_auto'
              : 'plugin_default',
          frameWidth: _statInt(values['frameWidth']),
          frameHeight: _statInt(values['frameHeight']),
          encoderAverageQp: averageEncoderQp,
          encoderAverageEncodeTimeMs: averageEncodeTimeMs,
          nackCount: _statInt(values['nackCount']),
          pliCount: _statInt(values['pliCount']),
          packetsSent: _statInt(values['packetsSent']),
          packetsLost: packetsLost == null
              ? null
              : (packetsLost < 0 ? 0 : packetsLost),
          fractionLost: fractionLost?.clamp(0.0, 1.0).toDouble(),
          roundTripTimeMs: roundTripSeconds == null
              ? null
              : roundTripSeconds * 1000.0,
          qualityLimitationReason: values['qualityLimitationReason']
              ?.toString(),
          codec: codec,
          connectionState:
              _connectionStateDiagnostic ??
              _connectionStateName(peerConnection.connectionState),
          iceConnectionState:
              _iceConnectionStateDiagnostic ??
              _iceConnectionStateName(peerConnection.iceConnectionState),
          candidatePairSequence: _candidatePairSequence == 0
              ? null
              : _candidatePairSequence,
          localCandidateType: _localCandidateType,
          remoteCandidateType: _remoteCandidateType,
          transportProtocol: _transportProtocol,
        ),
      );
    } catch (_) {
      // Diagnostics must never interrupt the live camera session.
    }
  }

  static int? _statInt(Object? value) => value is num ? value.round() : null;

  static double? _statDouble(Object? value) =>
      value is num ? value.toDouble() : null;

  static String? _connectionStateName(RTCPeerConnectionState? state) =>
      state?.name.replaceFirst('RTCPeerConnectionState', '').toLowerCase();

  static String? _iceConnectionStateName(RTCIceConnectionState? state) =>
      state?.name.replaceFirst('RTCIceConnectionState', '').toLowerCase();

  int? _settingInt(String key) => _statInt(_captureSettings[key]);

  double? _settingDouble(String key) => _statDouble(_captureSettings[key]);

  void _handleTransportConnected(int generation) {
    if (_disposed || generation != _generation) return;
    if (_mediaObserved) {
      _setState(LiveCameraState.streaming);
      _resumePendingQuestionIfPossible();
      return;
    }
    if (_state != LiveCameraState.fallingBack) {
      _setState(LiveCameraState.transportConnected);
    }
    _scheduleMediaFlowWatchdog(generation);
  }

  void _scheduleMediaFlowWatchdog(int generation) {
    _mediaFlowTimer?.cancel();
    _mediaFlowTimer = Timer(liveCameraMediaFlowTimeout, () {
      if (_disposed || generation != _generation || _mediaObserved) return;
      final action = evaluateLiveMediaFlow(
        bytesSent: 0,
        framesEncoded: 0,
        timedOut: true,
        fallbackAttempted: _fallbackAttempted,
      );
      if (action == LiveMediaFlowAction.fallback720p) {
        unawaited(_attempt720pFallback(generation));
      } else if (action == LiveMediaFlowAction.fail) {
        unawaited(_fail(generation, 'media_not_flowing'));
      }
    });
  }

  void _markMediaFlowing(int generation) {
    if (_disposed || generation != _generation || _mediaObserved) return;
    _mediaObserved = true;
    _mediaFlowTimer?.cancel();
    _mediaFlowTimer = null;
    if (_peerConnection?.connectionState ==
        RTCPeerConnectionState.RTCPeerConnectionStateConnected) {
      _setState(LiveCameraState.streaming);
      _resumePendingQuestionIfPossible();
    }
  }

  Future<void> _attempt720pFallback(int generation) async {
    if (_disposed ||
        generation != _generation ||
        _mediaObserved ||
        _fallbackAttempted) {
      return;
    }
    final sender = _videoSender;
    final originalStream = _stream;
    if (sender == null || originalStream == null) {
      await _fail(generation, 'media_not_flowing');
      return;
    }

    _fallbackAttempted = true;
    _mediaFlowTimer?.cancel();
    _mediaFlowTimer = null;
    _setState(LiveCameraState.fallingBack);
    MediaStream? fallbackStream;
    try {
      fallbackStream = await navigator.mediaDevices.getUserMedia(
        liveCameraFallbackMediaConstraints,
      );
      _ensureActive(generation);
      final tracks = fallbackStream.getVideoTracks();
      if (tracks.isEmpty) {
        throw const _LiveCameraFailure('media_not_flowing');
      }
      final fallbackTrack = tracks.first;
      final continuousAdjustments = await configureLiveCameraCaptureTrack(
        fallbackTrack,
      );
      await sender.replaceTrack(fallbackTrack);
      await _configureVideoSender(sender);
      _ensureActive(generation);

      _stream = fallbackStream;
      _captureSettings = fallbackTrack.getSettings();
      _continuousCameraAdjustments = continuousAdjustments;
      _renderer.srcObject = fallbackStream;
      _telemetryPreviousBytes = null;
      _telemetryPreviousSampledAtMs = null;
      _telemetryPreviousFramesEncoded = null;
      _telemetryPreviousQpSum = null;
      _telemetryPreviousTotalEncodeTime = null;
      await _stopAndDisposeStream(originalStream);
      if (_peerConnection?.connectionState ==
          RTCPeerConnectionState.RTCPeerConnectionStateConnected) {
        _setState(LiveCameraState.transportConnected);
        _scheduleMediaFlowWatchdog(generation);
      } else {
        _setState(LiveCameraState.connecting);
      }
    } catch (_) {
      if (fallbackStream != null && fallbackStream != _stream) {
        await _stopAndDisposeStream(fallbackStream);
      }
      await _fail(generation, 'media_not_flowing');
    }
  }

  Future<void> _stopAndDisposeStream(MediaStream stream) async {
    for (final track in stream.getTracks()) {
      try {
        await track.stop();
      } catch (_) {}
    }
    try {
      await stream.dispose();
    } catch (_) {}
  }

  void _configurePeerCallbacks(
    RTCPeerConnection peerConnection,
    int generation,
  ) {
    peerConnection.onConnectionState = (connectionState) {
      if (_disposed || generation != _generation) return;
      _connectionStateDiagnostic = _connectionStateName(connectionState);
      _reportTransportState(generation);
      if (connectionState ==
          RTCPeerConnectionState.RTCPeerConnectionStateConnected) {
        if (_recovery.recovered()) {
          _reportRecoveryEvent('temporary_recovery_success');
        }
        _handleTransportConnected(generation);
      } else if (connectionState ==
          RTCPeerConnectionState.RTCPeerConnectionStateDisconnected) {
        _beginConnectionRecovery(generation);
      } else if (connectionState ==
          RTCPeerConnectionState.RTCPeerConnectionStateFailed) {
        _recovery.cancel();
        unawaited(_beginTerminalReconnection(generation, 'connection_failed'));
      } else if (connectionState ==
          RTCPeerConnectionState.RTCPeerConnectionStateClosed) {
        _recovery.cancel();
        unawaited(_beginTerminalReconnection(generation, 'connection_closed'));
      }
    };
    peerConnection.onIceConnectionState = (iceState) {
      if (_disposed || generation != _generation) return;
      _iceConnectionStateDiagnostic = _iceConnectionStateName(iceState);
      _reportTransportState(generation);
      if (iceState == RTCIceConnectionState.RTCIceConnectionStateDisconnected) {
        _beginConnectionRecovery(generation);
      } else if (iceState ==
          RTCIceConnectionState.RTCIceConnectionStateFailed) {
        _recovery.cancel();
        unawaited(_beginTerminalReconnection(generation, 'ice_failed'));
      } else if (iceState ==
          RTCIceConnectionState.RTCIceConnectionStateClosed) {
        _recovery.cancel();
        unawaited(_beginTerminalReconnection(generation, 'ice_closed'));
      } else if ((iceState ==
                  RTCIceConnectionState.RTCIceConnectionStateConnected ||
              iceState ==
                  RTCIceConnectionState.RTCIceConnectionStateCompleted) &&
          peerConnection.connectionState ==
              RTCPeerConnectionState.RTCPeerConnectionStateConnected) {
        if (_recovery.recovered()) {
          _reportRecoveryEvent('temporary_recovery_success');
        }
        _handleTransportConnected(generation);
      }
    };
  }

  void _beginConnectionRecovery(int generation) {
    if (_disposed || generation != _generation) return;
    final started = _recovery.begin(
      onTimeout: () {
        if (_disposed || generation != _generation) return;
        _reportRecoveryEvent('temporary_recovery_timeout');
        unawaited(
          _fail(
            generation,
            'connection_recovery_failed',
            terminationReason: 'recovery_timeout',
          ),
        );
      },
    );
    if (started) {
      _reportRecoveryEvent('temporary_recovery_start');
      _setState(LiveCameraState.reconnecting);
    }
  }

  void _reportRecoveryEvent(String event, {String? correlatedSessionId}) {
    final api = _api;
    final session = _session;
    if (api == null || session == null) return;
    unawaited(
      api
          .reportProducerTelemetry(
            session: session,
            telemetry: LiveProducerTelemetry(
              connectionState: _connectionStateDiagnostic,
              iceConnectionState: _iceConnectionStateDiagnostic,
              recoveryEvent: event,
              correlatedSessionId: correlatedSessionId,
            ),
          )
          .catchError((_) {
            // Recovery diagnostics must not affect reconnection.
          }),
    );
  }

  Future<void> _beginTerminalReconnection(int generation, String reason) {
    if (_disposed || generation != _generation) return Future.value();
    final current = _terminalReconnectOperation;
    if (current != null) return current;
    if (!_terminalReconnect.begin()) {
      if (_terminalReconnect.active) return Future.value();
      return _fail(
        generation,
        'terminal_reconnect_failed',
        terminationReason: reason,
      );
    }
    final operation = _performTerminalReconnection(generation, reason);
    _terminalReconnectOperation = operation;
    return operation.whenComplete(() {
      if (identical(_terminalReconnectOperation, operation)) {
        _terminalReconnectOperation = null;
      }
    });
  }

  Future<void> _performTerminalReconnection(
    int generation,
    String reason,
  ) async {
    final oldSession = _session;
    final api = _api;
    final stream = _stream;
    if (oldSession == null || api == null || stream == null) {
      _terminalReconnect.finish();
      await _fail(
        generation,
        'terminal_reconnect_failed',
        terminationReason: reason,
      );
      return;
    }

    _recovery.cancel();
    _markInFlightQuestionUncertain();
    _setState(LiveCameraState.reconnecting);
    _reportRecoveryEvent(
      'terminal_reconnection_start',
      correlatedSessionId: oldSession.id,
    );
    final reconnectGeneration = ++_generation;

    try {
      await (() async {
        await _releaseTransportForReconnect(
          reason: reason.contains('closed')
              ? 'connection_closed'
              : 'connection_failed',
        );
        _ensureActive(reconnectGeneration);
        await _negotiateFreshPeer(
          api,
          stream,
          reconnectGeneration,
          replacesSessionId: oldSession.id,
        );
        await _waitForStreaming(reconnectGeneration);
      })().timeout(liveCameraTerminalReconnectDeadline);
      _ensureActive(reconnectGeneration);
      _terminalReconnect.finish();
      _reportRecoveryEvent(
        'terminal_reconnection_success',
        correlatedSessionId: oldSession.id,
      );
      _resumePendingQuestionIfPossible();
    } on _OperationCancelled {
      _terminalReconnect.cancel();
      _reportRecoveryEvent(
        'terminal_reconnection_cancelled',
        correlatedSessionId: oldSession.id,
      );
    } on ApiException catch (error) {
      _terminalReconnect.finish();
      _reportRecoveryEvent(
        'terminal_reconnection_failure',
        correlatedSessionId: oldSession.id,
      );
      _cancelPendingQuestion('question_recovery_failed');
      await _fail(
        reconnectGeneration,
        error.code,
        terminationReason: 'terminal_reconnection_failed',
      );
    } on TimeoutException {
      _terminalReconnect.finish();
      _reportRecoveryEvent(
        'terminal_reconnection_failure',
        correlatedSessionId: oldSession.id,
      );
      _cancelPendingQuestion('question_recovery_failed');
      await _fail(
        reconnectGeneration,
        'terminal_reconnect_failed',
        terminationReason: 'terminal_reconnection_timeout',
      );
    } catch (_) {
      _terminalReconnect.finish();
      _reportRecoveryEvent(
        'terminal_reconnection_failure',
        correlatedSessionId: oldSession.id,
      );
      _cancelPendingQuestion('question_recovery_failed');
      await _fail(
        reconnectGeneration,
        'terminal_reconnect_failed',
        terminationReason: 'terminal_reconnection_failed',
      );
    }
  }

  Future<void> _waitForStreaming(int generation) async {
    while (true) {
      _ensureActive(generation);
      if (_state == LiveCameraState.streaming && _mediaObserved) return;
      await Future<void>.delayed(const Duration(milliseconds: 50));
    }
  }

  Future<void> _releaseTransportForReconnect({required String reason}) async {
    final peerConnection = _peerConnection;
    final api = _api;
    final session = _session;
    final observationService = _proactiveObservationService;
    ++_observationGeneration;
    _proactiveObservationService = null;
    _proactiveObservationsActive = false;
    _telemetryTimer?.cancel();
    _telemetryTimer = null;
    _mediaFlowTimer?.cancel();
    _mediaFlowTimer = null;
    _peerConnection = null;
    _videoSender = null;
    _session = null;
    _resetTransportTelemetryState();

    if (peerConnection != null) {
      peerConnection.onConnectionState = null;
      peerConnection.onIceConnectionState = null;
      peerConnection.onIceGatheringState = null;
    }
    if (observationService != null) {
      await observationService.stop(notifyBackend: false);
    }
    if (api != null && session != null) {
      try {
        await api.deleteSession(session, reason: reason);
      } catch (_) {}
    }
    if (peerConnection != null) {
      try {
        await peerConnection.close();
      } catch (_) {}
      try {
        await peerConnection.dispose();
      } catch (_) {}
    }
  }

  void _resetTransportTelemetryState() {
    _telemetryPreviousBytes = null;
    _telemetryPreviousSampledAtMs = null;
    _telemetryPreviousFramesEncoded = null;
    _telemetryPreviousQpSum = null;
    _telemetryPreviousTotalEncodeTime = null;
    _selectedCandidatePairId = null;
    _candidatePairSequence = 0;
    _localCandidateType = null;
    _remoteCandidateType = null;
    _transportProtocol = null;
    _connectionStateDiagnostic = null;
    _iceConnectionStateDiagnostic = null;
    _mediaObserved = false;
    _fallbackAttempted = false;
  }

  void _reportTransportState(int generation) {
    if (_disposed || generation != _generation) return;
    final api = _api;
    final session = _session;
    if (api == null || session == null) return;
    unawaited(
      api
          .reportProducerTelemetry(
            session: session,
            telemetry: LiveProducerTelemetry(
              connectionState: _connectionStateDiagnostic,
              iceConnectionState: _iceConnectionStateDiagnostic,
              candidatePairSequence: _candidatePairSequence == 0
                  ? null
                  : _candidatePairSequence,
              localCandidateType: _localCandidateType,
              remoteCandidateType: _remoteCandidateType,
              transportProtocol: _transportProtocol,
            ),
          )
          .catchError((_) {
            // Diagnostics must not affect recovery or camera cleanup.
          }),
    );
  }

  Future<void> _fail(
    int generation,
    String code, {
    String terminationReason = 'client_error',
  }) async {
    if (_disposed || generation != _generation) return;
    ++_generation;
    _recovery.cancel();
    _terminalReconnect.cancel();
    _invalidateQuestion();
    await _releaseResources(terminationReason: terminationReason);
    _setError(code);
  }

  @override
  Future<void> stop() {
    return _stopForReason('manual_stop');
  }

  Future<void> _stopForReason(String reason) {
    final current = _stopping;
    if (current != null) return current;
    final operation = _stop(reason);
    _stopping = operation;
    return operation.whenComplete(() {
      if (identical(_stopping, operation)) _stopping = null;
    });
  }

  Future<void> _stop(String reason) async {
    ++_generation;
    _recovery.cancel();
    _terminalReconnect.cancel();
    _invalidateQuestion();
    if (!_disposed) _setState(LiveCameraState.stopping);
    final starting = _starting;
    if (starting != null) {
      try {
        await starting;
      } catch (_) {}
    }
    final reconnecting = _terminalReconnectOperation;
    if (reconnecting != null) {
      try {
        await reconnecting;
      } catch (_) {}
    }
    await _releaseResources(terminationReason: reason);
    if (!_disposed) {
      _errorCode = null;
      _setState(LiveCameraState.idle);
    }
  }

  Future<void> _releaseResources({
    String terminationReason = 'client_stop',
  }) async {
    final stream = _stream;
    final peerConnection = _peerConnection;
    final api = _api;
    final session = _session;
    final observationService = _proactiveObservationService;
    _recovery.cancel();
    ++_observationGeneration;
    _proactiveObservationService = null;
    _proactiveObservationsActive = false;
    _proactiveObservationsErrorCode = null;
    _stream = null;
    _peerConnection = null;
    _videoSender = null;
    _telemetryTimer?.cancel();
    _telemetryTimer = null;
    _mediaFlowTimer?.cancel();
    _mediaFlowTimer = null;
    _resetTransportTelemetryState();
    _captureSettings = const {};
    _continuousCameraAdjustments = false;
    _api = null;
    _session = null;
    if (_rendererInitialized) _renderer.srcObject = null;

    if (peerConnection != null) {
      peerConnection.onConnectionState = null;
      peerConnection.onIceConnectionState = null;
      peerConnection.onIceGatheringState = null;
    }

    if (observationService != null) {
      await observationService.stop(notifyBackend: false);
    }

    // Tell the backend why this side is ending the session before stopping the
    // local media track. Otherwise the remote track-ended callback can win the
    // race and misattribute a manual or lifecycle stop to the backend.
    if (api != null && session != null) {
      try {
        await api.deleteSession(session, reason: terminationReason);
      } catch (_) {}
    }

    if (stream != null) await _stopAndDisposeStream(stream);
    if (peerConnection != null) {
      try {
        await peerConnection.close();
      } catch (_) {}
      try {
        await peerConnection.dispose();
      } catch (_) {}
    }
    api?.close();
    _notify();
  }

  @override
  void setProactiveObservationListener(ProactiveObservationHandler? listener) {
    _proactiveObservationListener = listener;
  }

  @override
  Future<void> setProactiveObservationsEnabled(bool enabled) async {
    if (_disposed || _proactiveObservationsEnabled == enabled) return;
    _proactiveObservationsEnabled = enabled;
    _proactiveObservationsErrorCode = null;

    if (!enabled) {
      final service = _proactiveObservationService;
      ++_observationGeneration;
      _proactiveObservationService = null;
      _proactiveObservationsActive = false;
      _notify();
      if (service != null) await service.stop();
      return;
    }

    _notify();
    final api = _api;
    final session = _session;
    if (api != null && session != null) {
      await _startProactiveObservations(api, session, _generation);
    }
  }

  Future<void> _startProactiveObservations(
    LiveCameraApi api,
    LiveSession session,
    int liveGeneration,
  ) async {
    if (_disposed ||
        !_proactiveObservationsEnabled ||
        liveGeneration != _generation ||
        _api != api ||
        _session != session) {
      return;
    }

    final existing = _proactiveObservationService;
    if (existing != null) return;
    final observationGeneration = ++_observationGeneration;
    late final ProactiveObservationService service;
    service = ProactiveObservationService(
      api: api,
      session: session,
      onObservation: (event) async {
        if (!_isCurrentObservation(
          service,
          observationGeneration,
          liveGeneration,
        )) {
          return;
        }
        await _proactiveObservationListener?.call(event);
      },
      onError: (code) {
        if (!_isCurrentObservation(
          service,
          observationGeneration,
          liveGeneration,
        )) {
          return;
        }
        _proactiveObservationsActive = false;
        _proactiveObservationsErrorCode = code;
        _proactiveObservationService = null;
        _notify();
      },
    );
    _proactiveObservationService = service;

    try {
      await service.start();
      if (!_isCurrentObservation(
        service,
        observationGeneration,
        liveGeneration,
      )) {
        return;
      }
      _proactiveObservationsActive = service.active;
      if (!service.active) {
        _proactiveObservationsErrorCode = 'proactive_observations_unavailable';
      }
      _notify();
    } on ApiException catch (error) {
      if (!_isCurrentObservation(
        service,
        observationGeneration,
        liveGeneration,
      )) {
        return;
      }
      _proactiveObservationsActive = false;
      _proactiveObservationsErrorCode = error.code;
      _proactiveObservationService = null;
      _notify();
    } catch (_) {
      if (!_isCurrentObservation(
        service,
        observationGeneration,
        liveGeneration,
      )) {
        return;
      }
      _proactiveObservationsActive = false;
      _proactiveObservationsErrorCode = 'proactive_observations_unavailable';
      _proactiveObservationService = null;
      _notify();
    }
  }

  bool _isCurrentObservation(
    ProactiveObservationService service,
    int observationGeneration,
    int liveGeneration,
  ) =>
      !_disposed &&
      _proactiveObservationsEnabled &&
      _proactiveObservationService == service &&
      observationGeneration == _observationGeneration &&
      liveGeneration == _generation;

  @override
  Future<void> askQuestion(String question, String language) async {
    final cleanQuestion = question.trim();
    if (cleanQuestion.isEmpty) {
      _questionErrorCode = 'empty_question';
      _questionResponse = null;
      _notify();
      return;
    }
    if (!canAskQuestion || _disposed) return;

    if (_state == LiveCameraState.reconnecting) {
      _queuePendingQuestion(cleanQuestion, language);
      return;
    }

    await _executeQuestion(cleanQuestion, language);
  }

  Future<void> _executeQuestion(String cleanQuestion, String language) async {
    if (_state != LiveCameraState.streaming ||
        _session == null ||
        _api == null) {
      _cancelPendingQuestion('camera_not_ready');
      return;
    }

    final generation = _questionGeneration;
    final session = _session!;
    final api = _api!;
    _questionRequestInFlight = true;
    _questionLoading = true;
    _questionResponse = null;
    _questionErrorCode = null;
    _notify();

    try {
      final response = await api.askQuestion(
        session: session,
        question: cleanQuestion,
        language: language,
      );
      if (_disposed ||
          generation != _questionGeneration ||
          _session != session ||
          _state != LiveCameraState.streaming) {
        return;
      }
      _questionResponse = response;
    } on ApiException catch (error) {
      if (_disposed || generation != _questionGeneration) return;
      _questionErrorCode = error.code;
    } catch (_) {
      if (_disposed || generation != _questionGeneration) return;
      _questionErrorCode = 'request_failed';
    } finally {
      if (generation == _questionGeneration) {
        _questionRequestInFlight = false;
      }
      if (!_disposed && generation == _questionGeneration) {
        _questionLoading = false;
        _notify();
      }
    }
  }

  void _queuePendingQuestion(String question, String language) {
    if (_pendingQuestion != null || _questionRequestInFlight) return;
    final pending = _PendingLiveQuestion(
      question: question,
      language: language,
      expiresAt: DateTime.now().add(liveCameraPendingQuestionWindow),
    );
    _pendingQuestion = pending;
    _questionLoading = true;
    _questionResponse = null;
    _questionErrorCode = null;
    _pendingQuestionTimer?.cancel();
    _pendingQuestionTimer = Timer(liveCameraPendingQuestionWindow, () {
      if (_pendingQuestion == pending) {
        _cancelPendingQuestion('question_recovery_failed');
      }
    });
    _notify();
  }

  void _resumePendingQuestionIfPossible() {
    final pending = _pendingQuestion;
    if (pending == null || _state != LiveCameraState.streaming) return;
    if (DateTime.now().isAfter(pending.expiresAt)) {
      _cancelPendingQuestion('question_recovery_failed');
      return;
    }
    _pendingQuestion = null;
    _pendingQuestionTimer?.cancel();
    _pendingQuestionTimer = null;
    _questionLoading = false;
    unawaited(_executeQuestion(pending.question, pending.language));
  }

  void _markInFlightQuestionUncertain() {
    if (!_questionRequestInFlight) return;
    ++_questionGeneration;
    _questionRequestInFlight = false;
    _questionLoading = false;
    _questionResponse = null;
    _questionErrorCode = 'question_status_uncertain';
    _pendingQuestion = null;
    _pendingQuestionTimer?.cancel();
    _pendingQuestionTimer = null;
    _notify();
  }

  void _cancelPendingQuestion(String code) {
    _pendingQuestion = null;
    _pendingQuestionTimer?.cancel();
    _pendingQuestionTimer = null;
    _questionRequestInFlight = false;
    _questionLoading = false;
    _questionResponse = null;
    _questionErrorCode = code;
    _notify();
  }

  @override
  void clearQuestion() {
    if (_disposed) return;
    _invalidateQuestion();
    _notify();
  }

  void _invalidateQuestion() {
    ++_questionGeneration;
    _questionRequestInFlight = false;
    _pendingQuestion = null;
    _pendingQuestionTimer?.cancel();
    _pendingQuestionTimer = null;
    _questionLoading = false;
    _questionResponse = null;
    _questionErrorCode = null;
  }

  void _ensureActive(int generation) {
    if (_disposed || generation != _generation) {
      throw const _OperationCancelled();
    }
  }

  void _setState(LiveCameraState value) {
    if (_disposed) return;
    _state = value;
    _notify();
  }

  void _setError(String code) {
    if (_disposed) return;
    _errorCode = code;
    _state = LiveCameraState.error;
    _notify();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      unawaited(_stopForReason('app_lifecycle'));
    }
  }

  @override
  Future<void> shutdown() async {
    if (_disposed) return;
    WidgetsBinding.instance.removeObserver(this);
    ++_generation;
    _recovery.cancel();
    _terminalReconnect.cancel();
    _invalidateQuestion();
    final reconnecting = _terminalReconnectOperation;
    if (reconnecting != null) {
      try {
        await reconnecting;
      } catch (_) {}
    }
    await _releaseResources(terminationReason: 'client_stop');
    if (_rendererInitialized) {
      await _renderer.dispose();
      _rendererInitialized = false;
    }
    _disposed = true;
    super.dispose();
  }
}

class _OperationCancelled implements Exception {
  const _OperationCancelled();
}

class _LiveCameraFailure implements Exception {
  const _LiveCameraFailure(this.code);

  final String code;
}

class _PendingLiveQuestion {
  const _PendingLiveQuestion({
    required this.question,
    required this.language,
    required this.expiresAt,
  });

  final String question;
  final String language;
  final DateTime expiresAt;
}
