import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:multimedia_ai/features/live_camera/data/live_camera_api.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';

void main() {
  test('creates a live session from the backend contract', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(
        request.url.toString(),
        'http://192.168.1.20:8000/api/v1/live/sessions',
      );
      return http.Response(
        jsonEncode({
          'session_id': '4a988188-fef5-4622-aac4-f9bbf7713772',
          'access_token': 'session-token',
          'status': 'created',
          'created_at': '2026-11-21T10:00:00Z',
          'expires_at': '2026-11-21T10:10:00Z',
        }),
        201,
      );
    });
    final api = LiveCameraApi(
      baseUrl: 'http://192.168.1.20:8000',
      client: client,
    );

    final session = await api.createSession();

    expect(session.id, '4a988188-fef5-4622-aac4-f9bbf7713772');
    expect(session.accessToken, 'session-token');
  });

  test(
    'correlates a replacement session without exposing old credentials',
    () async {
      final client = MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url.path, '/api/v1/live/sessions');
        expect(request.url.queryParameters, {
          'replaces_session_id': 'terminated-session',
        });
        expect(request.headers.containsKey('authorization'), isFalse);
        return http.Response(
          jsonEncode({
            'session_id': 'replacement-session',
            'access_token': 'replacement-token',
            'status': 'created',
            'created_at': '2026-11-29T20:00:00Z',
            'expires_at': '2026-11-29T20:10:00Z',
          }),
          201,
        );
      });
      final api = LiveCameraApi(baseUrl: 'https://norya.local', client: client);

      final session = await api.createSession(
        replacesSessionId: 'terminated-session',
      );

      expect(session.id, 'replacement-session');
      expect(session.accessToken, 'replacement-token');
    },
  );

  test('submits the SDP offer with session bearer authentication', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(
        request.url.toString(),
        'http://localhost:8000/api/v1/live/sessions/session-id/offer',
      );
      expect(request.headers['authorization'], 'Bearer session-token');
      expect(request.headers['content-type'], 'application/json');
      expect(jsonDecode(request.body), {'sdp': 'offer-sdp', 'type': 'offer'});
      return http.Response(
        jsonEncode({
          'sdp': 'answer-sdp',
          'type': 'answer',
          'status': 'connected',
          'expires_at': '2026-11-21T10:10:00Z',
        }),
        200,
      );
    });
    final api = LiveCameraApi(baseUrl: 'http://localhost:8000', client: client);
    const session = LiveSession(id: 'session-id', accessToken: 'session-token');

    final answer = await api.submitOffer(
      session: session,
      sdp: 'offer-sdp',
      type: 'offer',
    );

    expect(answer.sdp, 'answer-sdp');
    expect(answer.type, 'answer');
  });

  test('deletes the session with the same bearer token', () async {
    final client = MockClient((request) async {
      expect(request.method, 'DELETE');
      expect(request.url.path, '/api/v1/live/sessions/session-id');
      expect(request.url.queryParameters, {
        'reason': 'manual_stop',
        'initiating_side': 'mobile',
      });
      expect(request.headers['authorization'], 'Bearer session-token');
      return http.Response('', 204);
    });
    final api = LiveCameraApi(baseUrl: 'http://localhost:8000', client: client);

    await api.deleteSession(
      const LiveSession(id: 'session-id', accessToken: 'session-token'),
      reason: 'manual_stop',
    );
  });

  test('reports measured producer transport telemetry', () async {
    final client = MockClient((request) async {
      expect(request.method, 'PUT');
      expect(
        request.url.toString(),
        'http://localhost:8000/api/v1/live/sessions/session-id/telemetry',
      );
      expect(request.headers['authorization'], 'Bearer session-token');
      expect(jsonDecode(request.body), {
        'media_bitrate_bps': 1850000,
        'available_outgoing_bitrate_bps': 2800000,
        'target_encoder_bitrate_bps': 1800000,
        'encoder_fps': 24.0,
        'capture_width': 1920,
        'capture_height': 1080,
        'capture_fps': 20.0,
        'camera_focus_mode': 'continuous_auto',
        'camera_exposure_mode': 'continuous_auto',
        'frame_width': 720,
        'frame_height': 1280,
        'encoder_average_qp': 27.5,
        'encoder_average_encode_time_ms': 4.2,
        'nack_count': 3,
        'pli_count': 1,
        'packets_sent': 450,
        'packets_lost': 2,
        'fraction_lost': 0.004,
        'round_trip_time_ms': 8.5,
        'quality_limitation_reason': 'none',
        'codec': 'video/H264',
        'connection_state': 'connected',
        'ice_connection_state': 'completed',
        'candidate_pair_sequence': 2,
        'local_candidate_type': 'host',
        'remote_candidate_type': 'host',
        'transport_protocol': 'udp',
      });
      return http.Response('', 204);
    });
    final api = LiveCameraApi(baseUrl: 'http://localhost:8000', client: client);

    await api.reportProducerTelemetry(
      session: const LiveSession(
        id: 'session-id',
        accessToken: 'session-token',
      ),
      telemetry: const LiveProducerTelemetry(
        mediaBitrateBps: 1850000,
        availableOutgoingBitrateBps: 2800000,
        targetEncoderBitrateBps: 1800000,
        encoderFps: 24,
        captureWidth: 1920,
        captureHeight: 1080,
        captureFps: 20,
        cameraFocusMode: 'continuous_auto',
        cameraExposureMode: 'continuous_auto',
        frameWidth: 720,
        frameHeight: 1280,
        encoderAverageQp: 27.5,
        encoderAverageEncodeTimeMs: 4.2,
        nackCount: 3,
        pliCount: 1,
        packetsSent: 450,
        packetsLost: 2,
        fractionLost: 0.004,
        roundTripTimeMs: 8.5,
        qualityLimitationReason: 'none',
        codec: 'video/H264',
        connectionState: 'connected',
        iceConnectionState: 'completed',
        candidatePairSequence: 2,
        localCandidateType: 'host',
        remoteCandidateType: 'host',
        transportProtocol: 'udp',
      ),
    );
  });

  test('asks a live question with session bearer authentication', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(
        request.url.toString(),
        'http://localhost:8000/api/v1/live/sessions/session-id/ask',
      );
      expect(request.headers['authorization'], 'Bearer session-token');
      expect(jsonDecode(request.body), {
        'question': 'What is visible?',
        'language': 'en',
      });
      return http.Response(
        jsonEncode({
          'answer': 'A bottle is visible.',
          'language': 'en',
          'uncertain': false,
          'evidence': {
            'captured_at': '2026-11-21T14:14:10+02:00',
            'frame_id': 60,
          },
        }),
        200,
      );
    });
    final api = LiveCameraApi(baseUrl: 'http://localhost:8000', client: client);

    final response = await api.askQuestion(
      session: const LiveSession(
        id: 'session-id',
        accessToken: 'session-token',
      ),
      question: 'What is visible?',
      language: 'en',
    );

    expect(response.answer, 'A bottle is visible.');
    expect(response.evidence.frameId, 60);
  });

  test('maps a missing fresh snapshot to camera not ready', () async {
    final api = LiveCameraApi(
      baseUrl: 'http://localhost:8000',
      client: MockClient((request) async => http.Response('{}', 409)),
    );

    await expectLater(
      api.askQuestion(
        session: const LiveSession(
          id: 'session-id',
          accessToken: 'session-token',
        ),
        question: 'What is visible?',
        language: 'en',
      ),
      throwsA(
        isA<ApiException>().having(
          (error) => error.code,
          'code',
          'camera_not_ready',
        ),
      ),
    );
  });

  test('enables proactive observations with session authorization', () async {
    final api = LiveCameraApi(
      baseUrl: 'https://norya.local:8443',
      client: MockClient((request) async {
        expect(request.method, 'PUT');
        expect(
          request.url.toString(),
          'https://norya.local:8443/api/v1/live/sessions/session-id/observations',
        );
        expect(request.headers['authorization'], 'Bearer session-token');
        expect(jsonDecode(request.body), {'enabled': true});
        return http.Response(jsonEncode({'enabled': true, 'sequence': 7}), 200);
      }),
    );

    final state = await api.configureProactiveObservations(
      session: const LiveSession(
        id: 'session-id',
        accessToken: 'session-token',
      ),
      enabled: true,
    );

    expect(state.enabled, isTrue);
    expect(state.sequence, 7);
  });

  test('polls typed proactive events after the requested sequence', () async {
    final api = LiveCameraApi(
      baseUrl: 'https://norya.local:8443',
      client: MockClient((request) async {
        expect(request.method, 'GET');
        expect(request.url.queryParameters, {
          'after_sequence': '7',
          'wait_seconds': '20',
        });
        expect(request.headers['authorization'], 'Bearer session-token');
        return http.Response(
          jsonEncode({
            'enabled': true,
            'sequence': 8,
            'event': {
              'sequence': 8,
              'category': 'person',
              'position': 'center',
              'observed_at': '2026-11-28T10:00:00Z',
              'expires_at': '2026-11-28T10:00:03Z',
            },
          }),
          200,
        );
      }),
    );

    final result = await api.pollProactiveObservations(
      session: const LiveSession(
        id: 'session-id',
        accessToken: 'session-token',
      ),
      afterSequence: 7,
      waitSeconds: 20,
    );

    expect(result.sequence, 8);
    expect(result.event?.category.name, 'person');
    expect(result.event?.position.name, 'center');
  });

  test('maps unauthorized observation access to ended session', () async {
    final api = LiveCameraApi(
      baseUrl: 'https://norya.local:8443',
      client: MockClient((request) async => http.Response('{}', 401)),
    );

    await expectLater(
      api.pollProactiveObservations(
        session: const LiveSession(id: 'session-id', accessToken: 'wrong'),
        afterSequence: 0,
        waitSeconds: 20,
      ),
      throwsA(
        isA<ApiException>().having(
          (error) => error.code,
          'code',
          'session_ended',
        ),
      ),
    );
  });
}
