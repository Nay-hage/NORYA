import 'dart:convert';
import 'dart:ui' as ui;

import 'package:cupertino_ui/cupertino_ui.dart' as cupertino;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:multimedia_ai/app/app_controller.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';
import 'package:multimedia_ai/features/history/data/history_repository.dart';
import 'package:multimedia_ai/features/settings/data/settings_repository.dart';
import 'package:multimedia_ai/features/settings/presentation/settings_screen.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, Object?> _providerResponse({
  String provider = 'ollama',
  bool consent = false,
  bool configured = true,
  String? disclosure,
}) => {
  'provider': provider,
  'cloud_vision_consent': consent,
  'cloud_vision_consented_at': consent ? '2026-11-30T01:00:00Z' : null,
  'cloud_vision_consent_version': consent ? '2026-11-30-v1' : null,
  'cloud_processing_disclosure':
      disclosure ??
      'When OpenAI is explicitly selected, NORYA sends only the selected visual '
          'evidence, the question, capture times, and bounded advisory metadata to '
          "OpenAI for external processing. OpenAI's applicable API retention and "
          'abuse-monitoring policies apply. Local Qwen remains available separately. '
          'Consent can be withdrawn at any time and no cloud fallback is automatic.',
  'openai_configured': configured,
  'openai_model': 'gpt-6.1-terra',
  'cloud_max_images': 2,
  'cloud_daily_request_limit': 50,
  'cloud_monthly_request_limit': 500,
  'cloud_daily_spend_limit_microusd': 500000,
  'cloud_monthly_spend_limit_microusd': 5000000,
};

Future<AppController> _controller() async {
  final preferences = await SharedPreferences.getInstance();
  final controller = AppController(
    LocalHistoryRepository(preferences),
    SettingsRepository(preferences),
  );
  await controller.initialize();
  await controller.setBackendAddress('https://norya.test:8443');
  return controller;
}

FastApiClient Function(String) _clientFactory({
  required bool configured,
  required List<Map<String, dynamic>> updates,
  String? disclosure,
}) {
  return (baseUrl) => FastApiClient(
    baseUrl: baseUrl,
    client: MockClient((request) async {
      if (request.method == 'GET' && request.url.path == '/api/v1/privacy') {
        return http.Response(
          jsonEncode({
            'visual_memory_consent': true,
            'face_blurring_enabled': true,
            'retention_days': 30,
            'administration_enabled': true,
          }),
          200,
        );
      }
      if (request.url.path == '/api/v1/vision-provider') {
        expect(request.headers['authorization'], 'Bearer ephemeral-admin');
        if (request.method == 'GET') {
          return http.Response(
            jsonEncode(
              _providerResponse(configured: configured, disclosure: disclosure),
            ),
            200,
          );
        }
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        updates.add(body);
        return http.Response(
          jsonEncode(
            _providerResponse(
              provider: body['provider'] as String,
              consent: body['cloud_vision_consent'] as bool,
              configured: configured,
              disclosure: disclosure,
            ),
          ),
          200,
        );
      }
      return http.Response('Not found', 404);
    }),
  );
}

Future<void> _loadProvider(
  WidgetTester tester, {
  String loadPrivacyLabel = 'Load privacy settings',
  String privacyKeyLabel = 'Privacy access key',
}) async {
  await tester.ensureVisible(find.text(loadPrivacyLabel));
  await tester.tap(find.text(loadPrivacyLabel));
  await tester.pumpAndSettle();
  expect(tester.takeException(), isNull);
  final keyField = find.byWidgetPredicate(
    (widget) =>
        widget is TextField && widget.decoration?.labelText == privacyKeyLabel,
  );
  await tester.ensureVisible(keyField);
  await tester.enterText(keyField, 'ephemeral-admin');
  final loadProvider = find.byKey(const Key('loadProviderSettingsButton'));
  await tester.ensureVisible(loadProvider);
  await tester.tap(loadProvider);
  await tester.pumpAndSettle();
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets(
    'provider selection requires explicit consent and withdrawal is atomic',
    (tester) async {
      final semantics = tester.ensureSemantics();
      final updates = <Map<String, dynamic>>[];
      final controller = await _controller();
      await tester.pumpWidget(
        MaterialApp(
          localizationsDelegates: const [
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            cupertino.GlobalCupertinoLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
          ],
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: SettingsScreen(
              controller: controller,
              clientFactory: _clientFactory(configured: true, updates: updates),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await _loadProvider(tester);

      expect(find.text('Local AI — Qwen'), findsWidgets);
      expect(find.text('Cloud consent disabled'), findsOneWidget);
      expect(find.text('OpenAI configured'), findsOneWidget);
      final localSemantics = tester.getSemantics(
        find.byKey(const Key('localProviderOption')),
      );
      expect(localSemantics.flagsCollection.isButton, isTrue);
      expect(localSemantics.flagsCollection.isSelected, ui.Tristate.isTrue);

      final cloud = find.byKey(const Key('cloudProviderOption'));
      await tester.ensureVisible(cloud);
      await tester.tap(cloud);
      await tester.pumpAndSettle();

      expect(find.text('Allow external visual processing?'), findsOneWidget);
      expect(
        find.textContaining('no cloud fallback is automatic'),
        findsOneWidget,
      );
      final confirm = find.byKey(const Key('confirmCloudProviderButton'));
      expect(tester.widget<FilledButton>(confirm).onPressed, isNull);

      await tester.tap(find.byKey(const Key('cloudConsentCheckbox')));
      await tester.pump();
      expect(tester.widget<FilledButton>(confirm).onPressed, isNotNull);
      await tester.tap(confirm);
      await tester.pumpAndSettle();

      expect(updates.single, {
        'provider': 'openai',
        'cloud_vision_consent': true,
      });
      expect(find.text('Cloud consent enabled'), findsOneWidget);

      final local = find.byKey(const Key('localProviderOption'));
      await tester.ensureVisible(local);
      await tester.tap(local);
      await tester.pumpAndSettle();

      expect(updates.last, {
        'provider': 'ollama',
        'cloud_vision_consent': false,
      });
      expect(find.text('Cloud consent disabled'), findsOneWidget);
      semantics.dispose();
    },
  );

  for (final testCase in [
    (
      locale: const Locale('fr'),
      title: 'Autoriser le traitement visuel externe ?',
      disclosure: 'Lorsque OpenAI est explicitement sélectionné',
      loadPrivacy: 'Charger les réglages de confidentialité',
      privacyKey: 'Clé d’accès à la confidentialité',
    ),
    (
      locale: const Locale('ar'),
      title: 'هل تسمح بالمعالجة البصرية الخارجية؟',
      disclosure: 'عند اختيار OpenAI صراحةً',
      loadPrivacy: 'تحميل إعدادات الخصوصية',
      privacyKey: 'مفتاح الوصول إلى الخصوصية',
    ),
  ]) {
    testWidgets(
      'server disclosure is equivalent in ${testCase.locale.languageCode}',
      (tester) async {
        final controller = await _controller();
        await tester.pumpWidget(
          MaterialApp(
            locale: testCase.locale,
            localizationsDelegates: const [
              AppLocalizations.delegate,
              GlobalMaterialLocalizations.delegate,
              cupertino.GlobalCupertinoLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
            ],
            supportedLocales: AppLocalizations.supportedLocales,
            home: Scaffold(
              body: SettingsScreen(
                controller: controller,
                clientFactory: _clientFactory(configured: true, updates: []),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        await _loadProvider(
          tester,
          loadPrivacyLabel: testCase.loadPrivacy,
          privacyKeyLabel: testCase.privacyKey,
        );
        final cloud = find.byKey(const Key('cloudProviderOption'));
        await tester.ensureVisible(cloud);
        await tester.tap(cloud);
        await tester.pumpAndSettle();

        expect(find.text(testCase.title), findsOneWidget);
        expect(find.textContaining(testCase.disclosure), findsOneWidget);
        expect(
          tester
              .widget<FilledButton>(
                find.byKey(const Key('confirmCloudProviderButton')),
              )
              .onPressed,
          isNull,
        );
      },
    );
  }

  testWidgets('unknown server disclosure is shown unchanged', (tester) async {
    const serverDisclosure =
        'Policy v2: selected evidence and questions leave the local system.';
    final controller = await _controller();
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('fr'),
        localizationsDelegates: const [
          AppLocalizations.delegate,
          GlobalMaterialLocalizations.delegate,
          cupertino.GlobalCupertinoLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
        ],
        supportedLocales: AppLocalizations.supportedLocales,
        home: Scaffold(
          body: SettingsScreen(
            controller: controller,
            clientFactory: _clientFactory(
              configured: true,
              updates: [],
              disclosure: serverDisclosure,
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await _loadProvider(
      tester,
      loadPrivacyLabel: 'Charger les réglages de confidentialité',
      privacyKeyLabel: 'Clé d’accès à la confidentialité',
    );
    final cloud = find.byKey(const Key('cloudProviderOption'));
    await tester.ensureVisible(cloud);
    await tester.tap(cloud);
    await tester.pumpAndSettle();

    expect(find.text(serverDisclosure), findsOneWidget);
  });

  testWidgets(
    'unconfigured cloud provider remains accessible in Arabic at large text',
    (tester) async {
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final controller = await _controller();
      final updates = <Map<String, dynamic>>[];
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('ar'),
          localizationsDelegates: const [
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            cupertino.GlobalCupertinoLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
          ],
          supportedLocales: AppLocalizations.supportedLocales,
          home: Scaffold(
            body: SettingsScreen(
              controller: controller,
              clientFactory: _clientFactory(
                configured: false,
                updates: updates,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        tester
            .widget<Directionality>(find.byType(Directionality).first)
            .textDirection,
        TextDirection.rtl,
      );
      expect(find.text('مزوّد الذكاء الاصطناعي البصري'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await _loadProvider(
        tester,
        loadPrivacyLabel: 'تحميل إعدادات الخصوصية',
        privacyKeyLabel: 'مفتاح الوصول إلى الخصوصية',
      );
      final cloud = find.byKey(const Key('cloudProviderOption'));
      await tester.ensureVisible(cloud);
      final cloudInkWell = tester.widget<InkWell>(
        find.descendant(of: cloud, matching: find.byType(InkWell)),
      );
      expect(cloudInkWell.onTap, isNull);
      expect(
        find.textContaining('لم يتم إعداد OpenAI على هذا الخادم'),
        findsOneWidget,
      );
      expect(updates, isEmpty);
      expect(tester.takeException(), isNull);
    },
  );
}
