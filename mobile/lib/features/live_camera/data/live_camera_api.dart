import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../../../core/api/fast_api_client.dart';
import '../../../core/api/provider_error_mapper.dart';
import '../../../core/security/device_credential_store.dart';
import '../domain/proactive_observation.dart';
import 'live_question_models.dart';
import 'proactive_observation_api.dart';
import 'live_session.dart';

export 'live_session.dart';

class LiveSessionAnswer {
  const LiveSessionAnswer({required this.sdp, required this.type});

  final String sdp;
  final String type;
}

class LiveProducerTelemetry {
  const LiveProducerTelemetry({
    this.mediaBitrateBps,
    this.availableOutgoingBitrateBps,
    this.targetEncoderBitrateBps,
    this.encoderFps,
    this.captureWidth,
    this.captureHeight,
    this.captureFps,
    this.cameraFocusMode,
    this.cameraExposureMode,
    this.frameWidth,
    this.frameHeight,
    this.encoderAverageQp,
    this.encoderAverageEncodeTimeMs,
    this.nackCount,
    this.pliCount,
    this.packetsSent,
    this.packetsLost,
    this.fractionLost,
    this.roundTripTimeMs,
    this.qualityLimitationReason,
    this.codec,
    this.connectionState,
    this.iceConnectionState,
    this.candidatePairSequence,
    this.localCandidateType,
    this.remoteCandidateType,
    this.transportProtocol,
    this.recoveryEvent,
    this.correlatedSessionId,
  });

  final int? mediaBitrateBps;
  final int? availableOutgoingBitrateBps;
  final int? targetEncoderBitrateBps;
  final double? encoderFps;
  final int? captureWidth;
  final int? captureHeight;
  final double? captureFps;
  final String? cameraFocusMode;
  final String? cameraExposureMode;
  final int? frameWidth;
  final int? frameHeight;
  final double? encoderAverageQp;
  final double? encoderAverageEncodeTimeMs;
  final int? nackCount;
  final int? pliCount;
  final int? packetsSent;
  final int? packetsLost;
  final double? fractionLost;
  final double? roundTripTimeMs;
  final String? qualityLimitationReason;
  final String? codec;
  final String? connectionState;
  final String? iceConnectionState;
  final int? candidatePairSequence;
  final String? localCandidateType;
  final String? remoteCandidateType;
  final String? transportProtocol;
  final String? recoveryEvent;
  final String? correlatedSessionId;

  Map<String, dynamic> toJson() => {
    'media_bitrate_bps': mediaBitrateBps,
    'available_outgoing_bitrate_bps': availableOutgoingBitrateBps,
    'target_encoder_bitrate_bps': targetEncoderBitrateBps,
    'encoder_fps': encoderFps,
    'capture_width': captureWidth,
    'capture_height': captureHeight,
    'capture_fps': captureFps,
    'camera_focus_mode': cameraFocusMode,
    'camera_exposure_mode': cameraExposureMode,
    'frame_width': frameWidth,
    'frame_height': frameHeight,
    'encoder_average_qp': encoderAverageQp,
    'encoder_average_encode_time_ms': encoderAverageEncodeTimeMs,
    'nack_count': nackCount,
    'pli_count': pliCount,
    'packets_sent': packetsSent,
    'packets_lost': packetsLost,
    'fraction_lost': fractionLost,
    'round_trip_time_ms': roundTripTimeMs,
    'quality_limitation_reason': qualityLimitationReason,
    'codec': codec,
    'connection_state': connectionState,
    'ice_connection_state': iceConnectionState,
    'candidate_pair_sequence': candidatePairSequence,
    'local_candidate_type': localCandidateType,
    'remote_candidate_type': remoteCandidateType,
    'transport_protocol': transportProtocol,
    'recovery_event': recoveryEvent,
    'correlated_session_id': correlatedSessionId,
  }..removeWhere((_, value) => value == null);
}

class LiveCameraApi implements ProactiveObservationApi {
  LiveCameraApi({
    required String baseUrl,
    http.Client? client,
    DeviceCredentialProvider? deviceCredentialProvider,
    this.requestTimeout = const Duration(seconds: 20),
    this.questionTimeout = const Duration(seconds: 130),
    this.observationPollTimeout = const Duration(seconds: 25),
  }) : _baseUri = _validatedBaseUri(baseUrl),
       _client = client ?? http.Client(),
       _deviceCredentialProvider =
           deviceCredentialProvider ?? DeviceCredentialProviderRegistry.current;

  final Uri _baseUri;
  final http.Client _client;
  final DeviceCredentialProvider _deviceCredentialProvider;
  final Duration requestTimeout;
  final Duration questionTimeout;
  final Duration observationPollTimeout;

  static Uri _validatedBaseUri(String value) {
    final normalized = value.trim().replaceAll(RegExp(r'/+$'), '');
    final uri = Uri.tryParse(normalized);
    if (uri == null ||
        !uri.hasScheme ||
        !uri.hasAuthority ||
        (uri.scheme != 'http' && uri.scheme != 'https')) {
      throw const ApiException('invalid_backend_url');
    }
    return uri;
  }

  Uri _endpoint(String path) => _baseUri.replace(
    path: '${_baseUri.path.replaceAll(RegExp(r'/+$'), '')}$path',
  );

  Future<LiveSession> createSession({String? replacesSessionId}) async {
    try {
      final token = await _deviceCredentialProvider.readValidAccessToken();
      final endpoint = _endpoint('/api/v1/live/sessions');
      final response = await _client
          .post(
            replacesSessionId == null
                ? endpoint
                : endpoint.replace(
                    queryParameters: {'replaces_session_id': replacesSessionId},
                  ),
            headers: {if (token != null) 'Authorization': 'Bearer $token'},
          )
          .timeout(requestTimeout);
      if (response.statusCode == 401) {
        if (token != null) {
          await _deviceCredentialProvider.rejectCredential();
          throw const ApiException('device_credential_rejected');
        }
        throw const ApiException('device_pairing_required');
      }
      _ensureSuccess(response);
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      final id = body['session_id'] as String?;
      final accessToken = body['access_token'] as String?;
      if (id == null ||
          id.isEmpty ||
          accessToken == null ||
          accessToken.isEmpty) {
        throw const ApiException('invalid_response');
      }
      return LiveSession(id: id, accessToken: accessToken);
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<LiveSessionAnswer> submitOffer({
    required LiveSession session,
    required String sdp,
    required String type,
  }) async {
    try {
      final response = await _client
          .post(
            _endpoint('/api/v1/live/sessions/${session.id}/offer'),
            headers: {
              'Authorization': 'Bearer ${session.accessToken}',
              'Content-Type': 'application/json',
            },
            body: jsonEncode({'sdp': sdp, 'type': type}),
          )
          .timeout(requestTimeout);
      _ensureSuccess(response);
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      final answerSdp = body['sdp'] as String?;
      final answerType = body['type'] as String?;
      if (answerSdp == null ||
          answerSdp.isEmpty ||
          answerType == null ||
          answerType.isEmpty) {
        throw const ApiException('invalid_response');
      }
      return LiveSessionAnswer(sdp: answerSdp, type: answerType);
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<void> deleteSession(
    LiveSession session, {
    String reason = 'client_stop',
  }) async {
    try {
      final response = await _client
          .delete(
            _endpoint('/api/v1/live/sessions/${session.id}').replace(
              queryParameters: {'reason': reason, 'initiating_side': 'mobile'},
            ),
            headers: {'Authorization': 'Bearer ${session.accessToken}'},
          )
          .timeout(requestTimeout);
      if (response.statusCode == 404 || response.statusCode == 410) return;
      _ensureSuccess(response);
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<void> reportProducerTelemetry({
    required LiveSession session,
    required LiveProducerTelemetry telemetry,
  }) async {
    try {
      final response = await _client
          .put(
            _endpoint('/api/v1/live/sessions/${session.id}/telemetry'),
            headers: {
              'Authorization': 'Bearer ${session.accessToken}',
              'Content-Type': 'application/json',
            },
            body: jsonEncode(telemetry.toJson()),
          )
          .timeout(requestTimeout);
      _ensureSessionAvailable(response);
      _ensureSuccess(response);
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<LiveQuestionResponse> askQuestion({
    required LiveSession session,
    required String question,
    required String language,
  }) async {
    try {
      final response = await _client
          .post(
            _endpoint('/api/v1/live/sessions/${session.id}/ask'),
            headers: {
              'Authorization': 'Bearer ${session.accessToken}',
              'Content-Type': 'application/json',
            },
            body: jsonEncode({'question': question, 'language': language}),
          )
          .timeout(questionTimeout);
      if (response.statusCode == 401 ||
          response.statusCode == 404 ||
          response.statusCode == 410) {
        throw const ApiException('session_ended');
      }
      final providerError = providerApiErrorCode(
        response.statusCode,
        response.body,
      );
      if (providerError != null) throw ApiException(providerError);
      if (response.statusCode == 409) {
        throw const ApiException('camera_not_ready');
      }
      if (response.statusCode == 502) {
        throw const ApiException('invalid_response');
      }
      _ensureSuccess(response);
      return LiveQuestionResponse.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  @override
  Future<ProactiveObservationState> configureProactiveObservations({
    required LiveSession session,
    required bool enabled,
  }) async {
    try {
      final response = await _client
          .put(
            _endpoint('/api/v1/live/sessions/${session.id}/observations'),
            headers: {
              'Authorization': 'Bearer ${session.accessToken}',
              'Content-Type': 'application/json',
            },
            body: jsonEncode({'enabled': enabled}),
          )
          .timeout(requestTimeout);
      _ensureSessionAvailable(response);
      _ensureSuccess(response);
      return ProactiveObservationState.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on ArgumentError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  @override
  Future<ProactiveObservationPollResult> pollProactiveObservations({
    required LiveSession session,
    required int afterSequence,
    required int waitSeconds,
  }) async {
    try {
      final endpoint =
          _endpoint('/api/v1/live/sessions/${session.id}/observations/events')
              .replace(
                queryParameters: {
                  'after_sequence': '$afterSequence',
                  'wait_seconds': '$waitSeconds',
                },
              );
      final response = await _client
          .get(
            endpoint,
            headers: {'Authorization': 'Bearer ${session.accessToken}'},
          )
          .timeout(observationPollTimeout);
      _ensureSessionAvailable(response);
      _ensureSuccess(response);
      return ProactiveObservationPollResult.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on ArgumentError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  void close() => _client.close();

  static void _ensureSuccess(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) return;
    final providerError = providerApiErrorCode(
      response.statusCode,
      response.body,
    );
    if (providerError != null) throw ApiException(providerError);
    if (response.statusCode == 503) {
      throw const ApiException('service_unavailable');
    }
    if (response.statusCode == 504) {
      throw const ApiException('timeout');
    }
    throw ApiException('http_${response.statusCode}');
  }

  static void _ensureSessionAvailable(http.Response response) {
    if (response.statusCode == 401 ||
        response.statusCode == 404 ||
        response.statusCode == 410) {
      throw const ApiException('session_ended');
    }
  }
}
