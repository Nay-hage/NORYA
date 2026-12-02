import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:multimedia_ai/features/live_camera/presentation/live_camera_view_model.dart';

class _FakeTrack implements MediaStreamTrack {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('requests direct 1080p Darwin camera constraints at lower FPS', () {
    final video = liveCameraMediaConstraints['video'] as Map<String, dynamic>;

    expect(video['facingMode'], 'environment');
    expect(video['width'], 1920);
    expect(video['height'], 1080);
    expect(video['frameRate'], 20);
    expect(video['width'], isNot(isA<Map<String, dynamic>>()));
  });

  test('defines one bounded 720p fallback capture profile', () {
    final video =
        liveCameraFallbackMediaConstraints['video'] as Map<String, dynamic>;

    expect(video['facingMode'], 'environment');
    expect(video['width'], 1280);
    expect(video['height'], 720);
    expect(video['frameRate'], 20);
  });

  test('uses a congestion-aware 1080p bitrate envelope', () {
    expect(liveCameraMinBitrateBps, 1000000);
    expect(liveCameraStartBitrateBps, 4500000);
    expect(liveCameraMaxBitrateBps, 6000000);
    expect(liveCameraCaptureFps, 20);
  });

  test('allows balanced WebRTC degradation under congestion', () {
    expect(liveCameraDegradationPreference, RTCDegradationPreference.BALANCED);
  });

  test('adds adaptive H264 start and maximum bitrate hints', () {
    const offer =
        'v=0\r\n'
        'm=video 9 UDP/TLS/RTP/SAVPF 96 97\r\n'
        'a=rtpmap:96 H264/90000\r\n'
        'a=fmtp:96 profile-level-id=42e01f;packetization-mode=1\r\n'
        'a=rtpmap:97 rtx/90000\r\n';

    final tuned = tuneLiveCameraOfferSdp(offer);

    expect(tuned, contains('x-google-start-bitrate=4500'));
    expect(tuned, contains('x-google-min-bitrate=1000'));
    expect(tuned, contains('x-google-max-bitrate=6000'));
    expect(tuned, contains('profile-level-id=42e01f'));
  });

  test('reads the negotiated H264 level from the backend answer', () {
    const level31 =
        'v=0\r\n'
        'm=video 9 UDP/TLS/RTP/SAVPF 98 99\r\n'
        'a=rtpmap:98 H264/90000\r\n'
        'a=fmtp:98 packetization-mode=1;profile-level-id=42e01f\r\n';
    const level40 =
        'v=0\r\n'
        'm=video 9 UDP/TLS/RTP/SAVPF 98 99\r\n'
        'a=rtpmap:98 H264/90000\r\n'
        'a=fmtp:98 packetization-mode=1;profile-level-id=42e028\r\n';

    expect(negotiatedH264LevelIdc(level31), 0x1f);
    expect(negotiatedH264LevelIdc(level40), 0x28);
  });

  test('media flow requires encoded frames or transmitted bytes', () {
    expect(
      evaluateLiveMediaFlow(
        bytesSent: 0,
        framesEncoded: 0,
        timedOut: false,
        fallbackAttempted: false,
      ),
      LiveMediaFlowAction.wait,
    );
    expect(
      evaluateLiveMediaFlow(
        bytesSent: 1200,
        framesEncoded: 1,
        timedOut: false,
        fallbackAttempted: false,
      ),
      LiveMediaFlowAction.streaming,
    );
  });

  test('media timeout permits exactly one 720p fallback', () {
    expect(
      evaluateLiveMediaFlow(
        bytesSent: 0,
        framesEncoded: 0,
        timedOut: true,
        fallbackAttempted: false,
      ),
      LiveMediaFlowAction.fallback720p,
    );
    expect(
      evaluateLiveMediaFlow(
        bytesSent: 0,
        framesEncoded: 0,
        timedOut: true,
        fallbackAttempted: true,
      ),
      LiveMediaFlowAction.fail,
    );
  });

  test('enables continuous autofocus and exposure independently', () async {
    final calls = <String>[];
    final configured = await configureLiveCameraCaptureTrack(
      _FakeTrack(),
      focusModeSetter: (_) async => calls.add('focus'),
      exposureModeSetter: (_) async => calls.add('exposure'),
    );

    expect(configured, isTrue);
    expect(calls, ['focus', 'exposure']);
  });

  test('still configures exposure if autofocus configuration fails', () async {
    final calls = <String>[];
    final configured = await configureLiveCameraCaptureTrack(
      _FakeTrack(),
      focusModeSetter: (_) async => throw StateError('unsupported'),
      exposureModeSetter: (_) async => calls.add('exposure'),
    );

    expect(configured, isFalse);
    expect(calls, ['exposure']);
  });
}
