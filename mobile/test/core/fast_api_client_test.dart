import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:multimedia_ai/core/api/ask_models.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';
import 'package:multimedia_ai/core/api/vision_provider_models.dart';

Map<String, Object?> providerSettingsJson({
  String provider = 'ollama',
  bool consent = false,
  bool configured = true,
}) => {
  'provider': provider,
  'cloud_vision_consent': consent,
  'cloud_vision_consented_at': consent ? '2026-11-30T01:00:00Z' : null,
  'cloud_vision_consent_version': consent ? '2026-11-30-v1' : null,
  'cloud_processing_disclosure': 'Selected images leave the local server.',
  'openai_configured': configured,
  'openai_model': 'gpt-6.1-terra',
  'cloud_max_images': 2,
  'cloud_daily_request_limit': 50,
  'cloud_monthly_request_limit': 500,
  'cloud_daily_spend_limit_microusd': 500000,
  'cloud_monthly_spend_limit_microusd': 5000000,
};

void main() {
  test('GET root preserves the backend health contract', () async {
    final mock = MockClient((request) async {
      expect(request.method, 'GET');
      expect(request.url.toString(), 'http://192.168.1.20:8000/');
      return http.Response(
        jsonEncode({'message': 'Multimedia AI Backend is running!'}),
        200,
      );
    });
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000/',
      client: mock,
    );

    expect(await client.getRoot(), 'Multimedia AI Backend is running!');
    client.close();
  });

  test('POST ask preserves request and response formats', () async {
    final mock = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/ask');
      expect(jsonDecode(request.body), {
        'question': 'Where is my phone?',
        'language': 'en',
      });
      return http.Response(
        jsonEncode({
          'answer': 'It was last seen on a desk.',
          'language': 'en',
          'evidence': [
            {
              'frame_id': 48,
              'timestamp': '2026-11-16T20:10:00',
              'similarity': 0.84,
            },
          ],
          'uncertain': false,
        }),
        200,
      );
    });
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000',
      client: mock,
    );

    final response = await client.ask(
      const AskRequest(question: 'Where is my phone?', language: 'en'),
    );

    expect(response.answer, 'It was last seen on a desk.');
    expect(response.evidence.single.frameId, 48);
    expect(response.evidence.single.similarity, 0.84);
    expect(response.uncertain, isFalse);
    client.close();
  });

  test('rejects an incomplete backend address', () {
    expect(
      () => FastApiClient(baseUrl: 'localhost:8000'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.code,
          'code',
          'invalid_backend_url',
        ),
      ),
    );
  });

  test('preserves a definite DNS failure for local diagnostics', () async {
    final cause = SocketException(
      'Failed host lookup: backend.local',
      osError: const OSError('No such host', 8),
    );
    final mock = MockClient((_) async => throw cause);
    final client = FastApiClient(
      baseUrl: 'https://backend.local:8443',
      client: mock,
    );

    await expectLater(
      client.getRoot(),
      throwsA(
        isA<ApiException>()
            .having((error) => error.code, 'code', 'dns_resolution_failed')
            .having((error) => error.cause, 'cause', same(cause))
            .having(
              (error) => error.diagnosticCode,
              'diagnostic code',
              'dns_lookup_failure_os_8',
            ),
      ),
    );
    client.close();
  });

  test('preserves socket routing failures without calling them DNS', () async {
    final cause = SocketException(
      'Connection refused',
      osError: const OSError('Connection refused', 61),
    );
    final mock = MockClient((_) async => throw cause);
    final client = FastApiClient(
      baseUrl: 'https://backend.local:8443',
      client: mock,
    );

    await expectLater(
      client.getRoot(),
      throwsA(
        isA<ApiException>()
            .having((error) => error.code, 'code', 'network_route_failed')
            .having((error) => error.cause, 'cause', same(cause))
            .having(
              (error) => error.diagnosticCode,
              'diagnostic code',
              'socket_network_failure_os_61',
            ),
      ),
    );
    client.close();
  });

  test('preserves TLS validation failures', () async {
    final cause = HandshakeException('CERTIFICATE_VERIFY_FAILED');
    final mock = MockClient((_) async => throw cause);
    final client = FastApiClient(
      baseUrl: 'https://backend.local:8443',
      client: mock,
    );

    await expectLater(
      client.getRoot(),
      throwsA(
        isA<ApiException>()
            .having((error) => error.code, 'code', 'tls_validation_failed')
            .having((error) => error.cause, 'cause', same(cause))
            .having(
              (error) => error.diagnosticCode,
              'diagnostic code',
              'tls_certificate_validation_failure',
            ),
      ),
    );
    client.close();
  });

  test(
    'does not call an ambiguous TLS handshake a certificate failure',
    () async {
      final cause = HandshakeException('Peer closed during TLS negotiation');
      final mock = MockClient((_) async => throw cause);
      final client = FastApiClient(
        baseUrl: 'https://backend.local:8443',
        client: mock,
      );

      await expectLater(
        client.getRoot(),
        throwsA(
          isA<ApiException>()
              .having((error) => error.code, 'code', 'connection_failed')
              .having((error) => error.cause, 'cause', same(cause))
              .having(
                (error) => error.diagnosticCode,
                'diagnostic code',
                'tls_handshake_failure',
              ),
        ),
      );
      client.close();
    },
  );

  test('does not misclassify an ambiguous client failure', () async {
    final cause = http.ClientException('Connection closed unexpectedly');
    final mock = MockClient((_) async => throw cause);
    final client = FastApiClient(
      baseUrl: 'https://backend.local:8443',
      client: mock,
    );

    await expectLater(
      client.getRoot(),
      throwsA(
        isA<ApiException>()
            .having((error) => error.code, 'code', 'connection_failed')
            .having((error) => error.cause, 'cause', same(cause))
            .having(
              (error) => error.diagnosticCode,
              'diagnostic code',
              'http_client_failure',
            ),
      ),
    );
    client.close();
  });

  test('classifies a health timeout without losing its cause', () async {
    final mock = MockClient((_) => Completer<http.Response>().future);
    final client = FastApiClient(
      baseUrl: 'https://backend.local:8443',
      client: mock,
      healthTimeout: const Duration(milliseconds: 1),
    );

    await expectLater(
      client.getRoot(),
      throwsA(
        isA<ApiException>()
            .having((error) => error.code, 'code', 'timeout')
            .having((error) => error.cause, 'cause', isA<TimeoutException>())
            .having(
              (error) => error.diagnosticCode,
              'diagnostic code',
              'request_timeout',
            ),
      ),
    );
    client.close();
  });

  test('rejects malformed or incomplete health responses', () async {
    for (final body in ['not json', '{}', '[]', '{"message":""}']) {
      final mock = MockClient((_) async => http.Response(body, 200));
      final client = FastApiClient(
        baseUrl: 'https://backend.local:8443',
        client: mock,
      );

      await expectLater(
        client.getRoot(),
        throwsA(
          isA<ApiException>().having(
            (error) => error.code,
            'code',
            'invalid_response',
          ),
        ),
      );
      client.close();
    }
  });

  test('loads privacy preferences without an administrator key', () async {
    final mock = MockClient((request) async {
      expect(request.method, 'GET');
      expect(request.url.path, '/api/v1/privacy');
      expect(request.headers.containsKey('authorization'), isFalse);
      return http.Response(
        jsonEncode({
          'visual_memory_consent': false,
          'face_blurring_enabled': true,
          'retention_days': null,
          'administration_enabled': true,
        }),
        200,
      );
    });
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000',
      client: mock,
    );

    final preferences = await client.getPrivacyPreferences();

    expect(preferences.visualMemoryConsent, isFalse);
    expect(preferences.faceBlurringEnabled, isTrue);
    expect(preferences.retentionDays, isNull);
    expect(preferences.administrationEnabled, isTrue);
    client.close();
  });

  test('updates consent using a bearer key without persisting it', () async {
    final mock = MockClient((request) async {
      expect(request.method, 'PUT');
      expect(request.url.path, '/api/v1/privacy');
      expect(request.headers['authorization'], 'Bearer temporary-key');
      expect(jsonDecode(request.body), {
        'visual_memory_consent': true,
        'face_blurring_enabled': false,
        'retention_days': 30,
      });
      return http.Response(
        jsonEncode({
          'visual_memory_consent': true,
          'face_blurring_enabled': false,
          'retention_days': 30,
          'administration_enabled': true,
        }),
        200,
      );
    });
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000',
      client: mock,
    );

    final preferences = await client.updatePrivacyPreferences(
      administratorToken: 'temporary-key',
      visualMemoryConsent: true,
      faceBlurringEnabled: false,
      retentionDays: 30,
    );

    expect(preferences.visualMemoryConsent, isTrue);
    expect(preferences.faceBlurringEnabled, isFalse);
    expect(preferences.retentionDays, 30);
    client.close();
  });

  test(
    'loads protected provider settings without exposing credentials',
    () async {
      final mock = MockClient((request) async {
        expect(request.method, 'GET');
        expect(request.url.path, '/api/v1/vision-provider');
        expect(request.headers['authorization'], 'Bearer ephemeral-admin');
        expect(request.url.queryParameters.containsKey('api_key'), isFalse);
        return http.Response(jsonEncode(providerSettingsJson()), 200);
      });
      final client = FastApiClient(
        baseUrl: 'http://192.168.1.20:8000',
        client: mock,
      );

      final settings = await client.getVisionProviderSettings(
        administratorToken: 'ephemeral-admin',
      );

      expect(settings.provider, VisionProvider.ollama);
      expect(settings.cloudVisionConsent, isFalse);
      expect(settings.openAiConfigured, isTrue);
      expect(settings.cloudProcessingDisclosure, contains('leave'));
      client.close();
    },
  );

  test(
    'withdraws cloud consent atomically while selecting local Qwen',
    () async {
      final mock = MockClient((request) async {
        expect(request.method, 'PUT');
        expect(request.url.path, '/api/v1/vision-provider');
        expect(request.headers['authorization'], 'Bearer ephemeral-admin');
        expect(jsonDecode(request.body), {
          'provider': 'ollama',
          'cloud_vision_consent': false,
        });
        expect(request.body, isNot(contains('api_key')));
        return http.Response(jsonEncode(providerSettingsJson()), 200);
      });
      final client = FastApiClient(
        baseUrl: 'http://192.168.1.20:8000',
        client: mock,
      );

      final settings = await client.updateVisionProviderSettings(
        administratorToken: 'ephemeral-admin',
        provider: VisionProvider.ollama,
        cloudVisionConsent: false,
      );

      expect(settings.provider, VisionProvider.ollama);
      expect(settings.cloudVisionConsent, isFalse);
      client.close();
    },
  );

  test('retains the server-assigned cloud consent policy version', () async {
    final mock = MockClient((request) async {
      expect(jsonDecode(request.body), {
        'provider': 'openai',
        'cloud_vision_consent': true,
      });
      return http.Response(
        jsonEncode(providerSettingsJson(provider: 'openai', consent: true)),
        200,
      );
    });
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000',
      client: mock,
    );

    final settings = await client.updateVisionProviderSettings(
      administratorToken: 'ephemeral-admin',
      provider: VisionProvider.openai,
      cloudVisionConsent: true,
    );

    expect(settings.cloudVisionConsentVersion, '2026-11-30-v1');
    client.close();
  });

  test('classifies provider configuration and spending failures', () async {
    var response = http.Response(
      jsonEncode({'detail': 'OpenAI is not configured on this backend.'}),
      409,
    );
    final client = FastApiClient(
      baseUrl: 'http://192.168.1.20:8000',
      client: MockClient((_) async => response),
    );

    await expectLater(
      client.getVisionProviderSettings(administratorToken: 'admin'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.code,
          'code',
          'provider_not_configured',
        ),
      ),
    );

    response = http.Response(
      jsonEncode({
        'detail': 'The configured cloud vision usage limit was reached.',
      }),
      429,
    );
    await expectLater(
      client.ask(const AskRequest(question: 'What is here?', language: 'en')),
      throwsA(
        isA<ApiException>().having(
          (error) => error.code,
          'code',
          'provider_spending_limit',
        ),
      ),
    );
    client.close();
  });
}
