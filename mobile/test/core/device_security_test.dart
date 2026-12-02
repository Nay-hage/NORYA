import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:multimedia_ai/core/api/ask_models.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';
import 'package:multimedia_ai/core/security/device_auth_api.dart';
import 'package:multimedia_ai/core/security/device_auth_controller.dart';
import 'package:multimedia_ai/core/security/device_credential.dart';
import 'package:multimedia_ai/core/security/device_credential_store.dart';
import 'package:multimedia_ai/features/live_camera/data/live_camera_api.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('iOS Keychain credential storage', () {
    const channel = MethodChannel('com.multimediaai.norya/device_credential');
    String? storedPayload;

    setUp(() {
      storedPayload = null;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (call) async {
            switch (call.method) {
              case 'read':
                return storedPayload;
              case 'write':
                storedPayload = (call.arguments as Map)['value'] as String;
                return null;
              case 'delete':
                storedPayload = null;
                return null;
            }
            throw MissingPluginException();
          });
    });

    tearDown(() {
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null);
    });

    test(
      'round-trips the complete credential outside SharedPreferences',
      () async {
        final store = KeychainDeviceCredentialStore(channel: channel);
        final credential = _credential();

        await store.write(credential);
        final restored = await store.read();

        expect(restored?.deviceId, credential.deviceId);
        expect(restored?.accessToken, credential.accessToken);
        expect(restored?.expiresAt, credential.expiresAt);
        expect(jsonDecode(storedPayload!)['access_token'], 'device-secret');
      },
    );

    test('does not return an expired token for protected requests', () async {
      final store = KeychainDeviceCredentialStore(
        channel: channel,
        utcNow: () => DateTime.utc(2027),
      );
      await store.write(_credential(expiresAt: DateTime.utc(2026, 12, 1)));

      expect(await store.readValidAccessToken(), isNull);
      expect(await store.read(), isNotNull);
    });

    test('credential rejection removes the Keychain item', () async {
      final store = KeychainDeviceCredentialStore(channel: channel);
      await store.write(_credential());

      await store.rejectCredential();

      expect(await store.read(), isNull);
    });
  });

  group('device pairing', () {
    test(
      'claims an eight-digit code and stores the issued credential',
      () async {
        final store = _MemoryCredentialStore();
        late http.Request captured;
        final controller = DeviceAuthController(
          store: store,
          apiFactory: () => DeviceAuthApi(
            baseUrl: 'https://norya.local:8443',
            client: MockClient((request) async {
              captured = request;
              return http.Response(jsonEncode(_credentialJson()), 201);
            }),
          ),
        );

        final paired = await controller.pair(
          pairingCode: '12345678',
          deviceName: 'Test iPhone',
        );

        expect(paired, isTrue);
        expect(controller.state, DeviceAuthState.paired);
        expect(store.value?.accessToken, 'device-secret');
        expect(captured.url.path, '/api/v1/auth/pairing-codes/claim');
        expect(captured.headers.containsKey('authorization'), isFalse);
        expect(jsonDecode(captured.body), {
          'pairing_code': '12345678',
          'device_name': 'Test iPhone',
        });
      },
    );

    test('rejects malformed codes without contacting the backend', () async {
      var apiCreated = false;
      final controller = DeviceAuthController(
        store: _MemoryCredentialStore(),
        apiFactory: () {
          apiCreated = true;
          return DeviceAuthApi(baseUrl: 'https://norya.local:8443');
        },
      );

      expect(
        await controller.pair(pairingCode: '12 34', deviceName: 'Test iPhone'),
        isFalse,
      );
      expect(controller.errorCode, 'pairing_code_invalid');
      expect(apiCreated, isFalse);
    });

    test(
      'expired credentials are retained for a clear re-pairing status',
      () async {
        final store = _MemoryCredentialStore(
          _credential(expiresAt: DateTime.utc(2026, 11, 28, 10)),
        );
        var apiCreated = false;
        final controller = DeviceAuthController(
          store: store,
          utcNow: () => DateTime.utc(2026, 11, 28, 11),
          apiFactory: () {
            apiCreated = true;
            return DeviceAuthApi(baseUrl: 'https://norya.local:8443');
          },
        );

        await controller.initialize();

        expect(controller.state, DeviceAuthState.expired);
        expect(controller.credential, isNotNull);
        expect(apiCreated, isFalse);
      },
    );

    test('revoked credentials are removed and can be re-paired', () async {
      final store = _MemoryCredentialStore(_credential());
      final controller = DeviceAuthController(
        store: store,
        apiFactory: () => DeviceAuthApi(
          baseUrl: 'https://norya.local:8443',
          client: MockClient((_) async => http.Response('{}', 401)),
        ),
      );

      await controller.initialize();

      expect(controller.state, DeviceAuthState.revoked);
      expect(store.value, isNull);
    });

    test('unpair deletes only the secure credential', () async {
      final store = _MemoryCredentialStore(_credential());
      final controller = DeviceAuthController(
        store: store,
        apiFactory: () => DeviceAuthApi(baseUrl: 'https://norya.local:8443'),
      );

      expect(await controller.unpair(), isTrue);
      expect(controller.state, DeviceAuthState.unpaired);
      expect(store.value, isNull);
    });
  });

  group('protected request authorization', () {
    test('historical ask attaches the ordinary device credential', () async {
      final provider = _FakeCredentialProvider('device-secret');
      final client = FastApiClient(
        baseUrl: 'https://norya.local:8443',
        deviceCredentialProvider: provider,
        client: MockClient((request) async {
          expect(request.headers['authorization'], 'Bearer device-secret');
          return http.Response(
            jsonEncode({
              'answer': 'A bottle is visible.',
              'language': 'en',
              'evidence': <Object>[],
              'uncertain': false,
            }),
            200,
          );
        }),
      );

      await client.ask(
        const AskRequest(question: 'What did I see?', language: 'en'),
      );
      expect(provider.rejected, isFalse);
    });

    test('a rejected credential is cleared and reported distinctly', () async {
      final provider = _FakeCredentialProvider('revoked-secret');
      final client = FastApiClient(
        baseUrl: 'https://norya.local:8443',
        deviceCredentialProvider: provider,
        client: MockClient((_) async => http.Response('{}', 401)),
      );

      await expectLater(
        client.ask(
          const AskRequest(question: 'What did I see?', language: 'en'),
        ),
        throwsA(
          isA<ApiException>().having(
            (error) => error.code,
            'code',
            'device_credential_rejected',
          ),
        ),
      );
      expect(provider.rejected, isTrue);
    });

    test('auth-disabled compatibility omits the credential header', () async {
      final client = FastApiClient(
        baseUrl: 'https://norya.local:8443',
        deviceCredentialProvider: _FakeCredentialProvider(null),
        client: MockClient((request) async {
          expect(request.headers.containsKey('authorization'), isFalse);
          return http.Response(
            jsonEncode({
              'answer': 'No credential was required.',
              'language': 'en',
              'evidence': <Object>[],
              'uncertain': false,
            }),
            200,
          );
        }),
      );

      await client.ask(
        const AskRequest(question: 'What did I see?', language: 'en'),
      );
    });

    test(
      'live creation uses device auth but signaling keeps session auth',
      () async {
        final requests = <http.Request>[];
        final api = LiveCameraApi(
          baseUrl: 'https://norya.local:8443',
          deviceCredentialProvider: _FakeCredentialProvider('device-secret'),
          client: MockClient((request) async {
            requests.add(request);
            if (request.url.path.endsWith('/offer')) {
              return http.Response(
                jsonEncode({'sdp': 'answer', 'type': 'answer'}),
                200,
              );
            }
            return http.Response(
              jsonEncode({
                'session_id': 'session-id',
                'access_token': 'session-secret',
              }),
              201,
            );
          }),
        );

        final session = await api.createSession();
        await api.submitOffer(session: session, sdp: 'offer', type: 'offer');

        expect(requests[0].headers['authorization'], 'Bearer device-secret');
        expect(requests[1].headers['authorization'], 'Bearer session-secret');
      },
    );
  });
}

DeviceCredential _credential({DateTime? expiresAt}) => DeviceCredential(
  deviceId: 'device-id',
  deviceName: 'Test iPhone',
  accessToken: 'device-secret',
  tokenType: 'Bearer',
  permission: 'application',
  createdAt: DateTime.utc(2026, 11, 28),
  expiresAt: expiresAt ?? DateTime.utc(2027, 5, 27),
);

Map<String, dynamic> _credentialJson() => _credential().toJson();

class _MemoryCredentialStore implements DeviceCredentialStore {
  _MemoryCredentialStore([this.value]);

  DeviceCredential? value;

  @override
  Future<void> delete() async => value = null;

  @override
  Future<void> rejectCredential() => delete();

  @override
  Future<DeviceCredential?> read() async => value;

  @override
  Future<String?> readValidAccessToken() async => value?.accessToken;

  @override
  Future<void> write(DeviceCredential credential) async => value = credential;
}

class _FakeCredentialProvider implements DeviceCredentialProvider {
  _FakeCredentialProvider(this.token);

  String? token;
  bool rejected = false;

  @override
  Future<String?> readValidAccessToken() async => token;

  @override
  Future<void> rejectCredential() async {
    rejected = true;
    token = null;
  }
}
