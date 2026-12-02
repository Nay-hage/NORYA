import 'package:cupertino_ui/cupertino_ui.dart' as cupertino;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:multimedia_ai/core/security/device_auth_api.dart';
import 'package:multimedia_ai/core/security/device_auth_controller.dart';
import 'package:multimedia_ai/core/security/device_credential.dart';
import 'package:multimedia_ai/core/security/device_credential_store.dart';
import 'package:multimedia_ai/features/settings/presentation/device_pairing_screen.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations.dart';

void main() {
  testWidgets('pairing screen is accessible and enforces eight digits', (
    tester,
  ) async {
    final store = _MemoryStore();
    var backendCalls = 0;
    final controller = DeviceAuthController(
      store: store,
      apiFactory: () => DeviceAuthApi(
        baseUrl: 'https://norya.local:8443',
        client: MockClient((_) async {
          backendCalls++;
          return http.Response('{}', 500);
        }),
      ),
    );

    await tester.pumpWidget(_app(controller));
    await tester.pumpAndSettle();

    expect(find.text('Pair this iPhone'), findsOneWidget);
    expect(find.byKey(const Key('devicePairingCodeField')), findsOneWidget);
    expect(find.byKey(const Key('pairDeviceButton')), findsOneWidget);

    await tester.enterText(
      find.byKey(const Key('devicePairingCodeField')),
      '1234',
    );
    await tester.tap(find.byKey(const Key('pairDeviceButton')));
    await tester.pumpAndSettle();

    expect(find.textContaining('valid eight-digit'), findsOneWidget);
    expect(backendCalls, 0);
  });

  testWidgets('Arabic pairing screen uses RTL and localized content', (
    tester,
  ) async {
    final controller = DeviceAuthController(
      store: _MemoryStore(),
      apiFactory: () => DeviceAuthApi(baseUrl: 'https://norya.local:8443'),
    );

    await tester.pumpWidget(_app(controller, locale: const Locale('ar')));
    await tester.pumpAndSettle();

    expect(find.text('ربط هذا الـ iPhone'), findsOneWidget);
    expect(
      Directionality.of(tester.element(find.byType(Scaffold))),
      TextDirection.rtl,
    );
  });
}

Widget _app(
  DeviceAuthController controller, {
  Locale locale = const Locale('en'),
}) {
  return MaterialApp(
    locale: locale,
    supportedLocales: AppLocalizations.supportedLocales,
    localizationsDelegates: const [
      AppLocalizations.delegate,
      GlobalMaterialLocalizations.delegate,
      cupertino.GlobalCupertinoLocalizations.delegate,
      GlobalWidgetsLocalizations.delegate,
    ],
    home: DevicePairingScreen(
      baseUrl: 'https://norya.local:8443',
      controller: controller,
    ),
  );
}

class _MemoryStore implements DeviceCredentialStore {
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
