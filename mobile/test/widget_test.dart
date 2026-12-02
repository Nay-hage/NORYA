import 'dart:convert';

import 'package:cupertino_ui/cupertino_ui.dart' as cupertino;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:multimedia_ai/app/app.dart';
import 'package:multimedia_ai/app/app_controller.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';
import 'package:multimedia_ai/core/voice/voice_interaction_coordinator.dart';
import 'package:multimedia_ai/core/voice/wake_word_coordinator.dart';
import 'package:multimedia_ai/features/ask_ai/presentation/ask_ai_screen.dart';
import 'package:multimedia_ai/features/history/data/history_repository.dart';
import 'package:multimedia_ai/features/history/domain/history_entry.dart';
import 'package:multimedia_ai/features/live_camera/presentation/live_camera_view_model.dart';
import 'package:multimedia_ai/features/live_camera/data/live_question_models.dart';
import 'package:multimedia_ai/features/settings/data/settings_repository.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<AppController> _createController() async {
  final preferences = await SharedPreferences.getInstance();
  final controller = AppController(
    LocalHistoryRepository(preferences),
    SettingsRepository(preferences),
  );
  await controller.initialize();
  return controller;
}

WakeWordCoordinator _createWakeCoordinator(
  VoiceInteractionCoordinator voiceCoordinator,
  String language,
) {
  return WakeWordCoordinator(
    sessionGate: voiceCoordinator.sessionGate,
    language: language,
    recognizer: voiceCoordinator.recognizer,
    synthesizer: voiceCoordinator.synthesizer,
    confirmationCue: () async {},
    disposeAdapters: false,
    restartDelay: const Duration(days: 1),
  );
}

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  testWidgets('starts and stops the live camera from accessible controls', (
    tester,
  ) async {
    final controller = await _createController();
    final cameraController = _FakeLiveCameraController();
    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: cameraController,
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Meet NORYA'), findsOneWidget);
    expect(
      find.textContaining('Backend address not configured'),
      findsOneWidget,
    );

    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();

    expect(find.text('Camera preview'), findsOneWidget);
    expect(find.text('Camera not connected'), findsOneWidget);
    expect(find.text('Start camera'), findsOneWidget);
    expect(find.text('Stop camera'), findsOneWidget);

    await tester.ensureVisible(find.text('Start camera'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Start camera'));
    await tester.pump();
    expect(find.text('Camera connected and streaming.'), findsOneWidget);

    await tester.ensureVisible(find.text('Ask about this view'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('liveQuestionField')),
      'What am I looking at?',
    );
    await tester.tap(find.text('Ask about this view'));
    await tester.pump();
    expect(find.text('A bottle is visible.'), findsOneWidget);
    expect(find.textContaining('2026-11-21T14:14:10+02:00'), findsOneWidget);

    await tester.ensureVisible(find.text('Stop camera'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Stop camera'));
    await tester.pump();
    expect(find.textContaining('The camera is off.'), findsOneWidget);
  });

  testWidgets('Arabic locale uses right-to-left direction', (tester) async {
    final controller = await _createController();
    await controller.setLocale(const Locale('ar'));

    await tester.pumpWidget(MultimediaAiApp(controller: controller));
    await tester.pumpAndSettle();

    expect(find.text('تعرّف على NORYA'), findsOneWidget);
    final directionality = tester.widget<Directionality>(
      find.byType(Directionality).first,
    );
    expect(directionality.textDirection, TextDirection.rtl);
  });

  testWidgets('large Dynamic Type keeps primary navigation usable', (
    tester,
  ) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final controller = await _createController();
    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: _FakeLiveCameraController(),
      ),
    );
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.byType(NavigationDestination), findsNWidgets(5));
    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('Settings'), findsWidgets);
  });

  testWidgets('proactive observations are disabled by default and persist', (
    tester,
  ) async {
    final controller = await _createController();
    final cameraController = _FakeLiveCameraController();
    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: cameraController,
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    final toggle = find.byKey(const Key('proactiveObservationsToggle'));
    await tester.ensureVisible(toggle);
    expect(tester.widget<SwitchListTile>(toggle).value, isFalse);

    await tester.tap(toggle);
    await tester.pumpAndSettle();

    expect(controller.proactiveObservationsEnabled, isTrue);
    expect(cameraController.proactiveObservationsEnabled, isTrue);
    final preferences = await SharedPreferences.getInstance();
    expect(preferences.getBool('proactive_observations_enabled'), isTrue);
    expect(find.text('Proactive Observations'), findsOneWidget);
    expect(find.textContaining('not navigation or safety'), findsOneWidget);
  });

  testWidgets('Settings exposes privacy-safe Arabic voice diagnostics', (
    tester,
  ) async {
    final controller = await _createController();
    final synthesizer = _WidgetSpeechSynthesizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: _WidgetSpeechRecognizer(),
      synthesizer: synthesizer,
    );
    final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'en');
    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        voiceCoordinator: voiceCoordinator,
        wakeWordCoordinator: wakeCoordinator,
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    final tile = find.byKey(const Key('voiceDiagnosticsTile'));
    await tester.ensureVisible(tile);
    await tester.tap(tile);
    await tester.pumpAndSettle();

    expect(find.text('Latest selected voice'), findsOneWidget);
    expect(find.textContaining('Lebanese Arabic'), findsWidgets);
    expect(find.textContaining('selected-ar-lb'), findsNWidgets(2));
    expect(find.text('Installed Arabic voices'), findsOneWidget);
    expect(
      find.byKey(const Key('refreshVoiceDiagnosticsButton')),
      findsOneWidget,
    );

    await wakeCoordinator.shutdown();
    await voiceCoordinator.shutdown();
  });

  testWidgets(
    'automatic Hands-Free listening is explicit opt-in and persists',
    (tester) async {
      final controller = await _createController();
      await controller.setBackendAddress('http://192.168.1.20:8000');
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: _WidgetSpeechRecognizer(),
        synthesizer: _WidgetSpeechSynthesizer(),
      );
      final wakeCoordinator = WakeWordCoordinator(
        sessionGate: voiceCoordinator.sessionGate,
        language: 'en',
        recognizer: _WidgetSpeechRecognizer(),
        synthesizer: _WidgetSpeechSynthesizer(),
        confirmationCue: () async {},
        restartDelay: const Duration(days: 1),
      );
      await tester.pumpWidget(
        MultimediaAiApp(
          controller: controller,
          voiceCoordinator: voiceCoordinator,
          wakeWordCoordinator: wakeCoordinator,
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byType(NavigationDestination).at(4));
      await tester.pumpAndSettle();
      final toggle = find.byKey(const Key('automaticHandsFreeListeningToggle'));
      await tester.ensureVisible(toggle);
      expect(tester.widget<SwitchListTile>(toggle).value, isFalse);

      await tester.tap(toggle);
      await tester.pumpAndSettle();

      expect(controller.automaticHandsFreeListeningEnabled, isTrue);
      final preferences = await SharedPreferences.getInstance();
      expect(
        preferences.getBool('automatic_hands_free_listening_enabled'),
        isTrue,
      );

      await tester.tap(find.byType(NavigationDestination).at(3));
      await tester.pumpAndSettle();
      expect(wakeCoordinator.state, WakeWordState.listening);

      await tester.tap(find.byType(NavigationDestination).at(4));
      await tester.pumpAndSettle();
      expect(wakeCoordinator.enabled, isFalse);
    },
  );

  testWidgets('high contrast is user controlled and persists locally', (
    tester,
  ) async {
    final controller = await _createController();
    await tester.pumpWidget(MultimediaAiApp(controller: controller));
    await tester.pumpAndSettle();

    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    final toggle = find.byKey(const Key('highContrastToggle'));
    await tester.ensureVisible(toggle);
    expect(tester.widget<SwitchListTile>(toggle).value, isFalse);

    await tester.tap(toggle);
    await tester.pumpAndSettle();

    expect(controller.highContrastEnabled, isTrue);
    final preferences = await SharedPreferences.getInstance();
    expect(preferences.getBool('high_contrast_enabled'), isTrue);
    expect(tester.widget<SwitchListTile>(toggle).value, isTrue);
  });

  testWidgets('history supports date groups, search, and uncertainty filters', (
    tester,
  ) async {
    final controller = await _createController();
    await controller.addHistory(
      HistoryEntry(
        id: 'older-uncertain',
        question: 'Where are my keys?',
        answer: 'They may be beside the blue cup.',
        language: 'en',
        createdAt: DateTime.now().subtract(const Duration(days: 3)),
        uncertain: true,
        evidence: const [],
      ),
    );
    await controller.addHistory(
      HistoryEntry(
        id: 'today-confident',
        question: 'Where is my phone?',
        answer: 'It is on the desk.',
        language: 'en',
        createdAt: DateTime.now(),
        uncertain: false,
        evidence: const [],
      ),
    );
    await tester.pumpWidget(MultimediaAiApp(controller: controller));
    await tester.pumpAndSettle();

    final historyButton = find.byTooltip('History');
    await tester.ensureVisible(historyButton);
    await tester.tap(historyButton);
    await tester.pumpAndSettle();

    expect(find.text('Today'), findsOneWidget);
    expect(find.text('Earlier'), findsOneWidget);
    expect(find.text('Where is my phone?'), findsOneWidget);
    expect(find.text('Where are my keys?'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('historySearchField')), 'keys');
    await tester.pumpAndSettle();
    expect(find.text('Where are my keys?'), findsOneWidget);
    expect(find.text('Where is my phone?'), findsNothing);

    await tester.enterText(find.byKey(const Key('historySearchField')), '');
    await tester.tap(find.text('Uncertain'));
    await tester.pumpAndSettle();
    expect(find.text('Where are my keys?'), findsOneWidget);
    expect(find.text('Where is my phone?'), findsNothing);
  });

  testWidgets(
    'dedicated hands free screen exposes accessible start and status',
    (tester) async {
      final controller = await _createController();
      await controller.setBackendAddress('http://192.168.1.20:8000');
      final recognizer = _WidgetSpeechRecognizer();
      final synthesizer = _WidgetSpeechSynthesizer();
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: _WidgetSpeechRecognizer(),
        synthesizer: _WidgetSpeechSynthesizer(),
      );
      final wakeCoordinator = WakeWordCoordinator(
        sessionGate: voiceCoordinator.sessionGate,
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        restartDelay: const Duration(days: 1),
      );

      await tester.pumpWidget(
        MultimediaAiApp(
          controller: controller,
          voiceCoordinator: voiceCoordinator,
          wakeWordCoordinator: wakeCoordinator,
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byType(NavigationDestination).at(3));
      await tester.pumpAndSettle();

      expect(find.text('Hands-Free Assistant'), findsOneWidget);
      expect(find.text('Memory'), findsOneWidget);
      expect(find.text('Live'), findsOneWidget);
      expect(
        find.text('Say Hello, NORYA, Hey NORYA, Nora, or Nuria'),
        findsOneWidget,
      );
      expect(find.textContaining('Start camera'), findsOneWidget);
      final semantics = tester.getSemantics(
        find.byKey(const Key('handsFreeStartStopButton')),
      );
      expect(semantics.label, 'Start Hands-Free');
      expect(
        semantics.hint,
        'Starts wake-phrase listening in the selected mode.',
      );

      await tester.tap(find.byKey(const Key('handsFreeStartStopButton')));
      await tester.pumpAndSettle();

      expect(wakeCoordinator.state, WakeWordState.listening);
      expect(
        find.text('Hands-Free Mode is listening for a wake phrase.'),
        findsOneWidget,
      );
      expect(recognizer.lastLocaleId, 'en-US');

      recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
      await tester.pumpAndSettle();

      expect(synthesizer.spokenTexts, ["I'm listening."]);

      await tester.tap(find.byKey(const Key('handsFreeStartStopButton')));
      await tester.pumpAndSettle();
      expect(wakeCoordinator.enabled, isFalse);

      await tester.tap(find.byType(NavigationDestination).at(4));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('handsFreeModeSwitch')), findsNothing);

      await wakeCoordinator.shutdown();
      await voiceCoordinator.shutdown();
    },
  );

  testWidgets('hands free historical question reuses Ask AI submission', (
    tester,
  ) async {
    final controller = await _createController();
    await controller.setBackendAddress('http://192.168.1.20:8000');
    final recognizer = _WidgetSpeechRecognizer();
    final synthesizer = _WidgetSpeechSynthesizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: synthesizer,
    );
    final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'en');
    wakeCoordinator.setActiveQuestionTarget(
      HandsFreeQuestionTargets.historical,
    );
    final submittedQuestions = <String>[];

    await tester.pumpWidget(
      MaterialApp(
        supportedLocales: AppLocalizations.supportedLocales,
        localizationsDelegates: const [
          AppLocalizations.delegate,
          GlobalMaterialLocalizations.delegate,
          cupertino.GlobalCupertinoLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
        ],
        home: Scaffold(
          body: AskAiScreen(
            controller: controller,
            voiceCoordinator: voiceCoordinator,
            wakeWordCoordinator: wakeCoordinator,
            clientFactory: (baseUrl) => FastApiClient(
              baseUrl: baseUrl,
              client: MockClient((request) async {
                submittedQuestions.add(
                  (jsonDecode(request.body) as Map<String, dynamic>)['question']
                      as String,
                );
                return http.Response.bytes(
                  utf8.encode(
                    jsonEncode({
                      'answer': 'A bottle is visible.',
                      'language': 'en',
                      'evidence': <Object>[],
                      'uncertain': false,
                    }),
                  ),
                  200,
                  headers: const {
                    'content-type': 'application/json; charset=utf-8',
                  },
                );
              }),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await wakeCoordinator.setEnabled(true);
    await tester.pumpAndSettle();
    recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
    await tester.pumpAndSettle();
    expect(voiceCoordinator.state, VoiceInteractionState.listening);

    recognizer.emit(
      const RecognizedSpeech(text: 'What is in front of me?', isFinal: true),
    );
    await tester.pumpAndSettle();

    expect(submittedQuestions, ['What is in front of me?']);
    expect(submittedQuestions, isNot(contains('Hello')));
    expect(find.text('A bottle is visible.'), findsOneWidget);
    expect(synthesizer.spokenTexts, ["I'm listening.", 'A bottle is visible.']);
    await wakeCoordinator.shutdown();
    await voiceCoordinator.shutdown();
  });

  testWidgets('hands free Live Camera question uses the active live session', (
    tester,
  ) async {
    final controller = await _createController();
    final cameraController = _FakeLiveCameraController();
    final recognizer = _WidgetSpeechRecognizer();
    final synthesizer = _WidgetSpeechSynthesizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: synthesizer,
    );
    final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'en');

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: cameraController,
        voiceCoordinator: voiceCoordinator,
        wakeWordCoordinator: wakeCoordinator,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Start camera'));
    await tester.tap(find.text('Start camera'));
    await tester.pumpAndSettle();

    await wakeCoordinator.setEnabled(true);
    await tester.pumpAndSettle();
    recognizer.emit(const RecognizedSpeech(text: 'Hey NORYA', isFinal: true));
    await tester.pumpAndSettle();
    expect(voiceCoordinator.state, VoiceInteractionState.listening);

    recognizer.emit(
      const RecognizedSpeech(text: 'What am I looking at?', isFinal: true),
    );
    await tester.pumpAndSettle();

    expect(cameraController.questions, ['What am I looking at?']);
    expect(cameraController.languages, ['en']);
    expect(find.text('A bottle is visible.'), findsOneWidget);
    expect(synthesizer.spokenTexts, ["I'm listening.", 'A bottle is visible.']);
    await wakeCoordinator.shutdown();
    await voiceCoordinator.shutdown();
  });

  testWidgets('Settings language immediately rebuilds Ask and Live screens', (
    tester,
  ) async {
    final controller = await _createController();
    await controller.setLocale(const Locale('ar'));

    await tester.pumpWidget(MultimediaAiApp(controller: controller));
    await tester.pumpAndSettle();

    await tester.tap(find.byType(NavigationDestination).at(2));
    await tester.pumpAndSettle();
    var field = tester.widget<TextField>(find.byType(TextField));
    expect(field.decoration?.labelText, 'سؤالك');
    expect(field.textDirection, TextDirection.rtl);

    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    await tester.tap(find.text('الفرنسية'));
    await tester.pumpAndSettle();

    expect(controller.locale.languageCode, 'fr');
    expect(find.text('Réglages'), findsWidgets);

    await tester.tap(find.byType(NavigationDestination).at(2));
    await tester.pumpAndSettle();
    field = tester.widget<TextField>(find.byType(TextField));
    expect(field.decoration?.labelText, 'Votre question');
    expect(field.textDirection, TextDirection.ltr);
    expect(find.text('سؤالك'), findsNothing);

    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();
    field = tester.widget<TextField>(
      find.byKey(const Key('liveQuestionField')),
    );
    expect(field.decoration?.labelText, 'Votre question');
    expect(field.textDirection, TextDirection.ltr);
    expect(find.text('الكاميرا المباشرة'), findsNothing);
  });

  testWidgets(
    'historical question and answer clear only when language changes',
    (tester) async {
      final controller = await _createController();
      await controller.setLocale(const Locale('ar'));
      await controller.setBackendAddress('http://192.168.1.20:8000');
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: _WidgetSpeechRecognizer(),
        synthesizer: _WidgetSpeechSynthesizer(),
      );
      final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'ar');

      FastApiClient clientFactory(String baseUrl) {
        return FastApiClient(
          baseUrl: baseUrl,
          client: MockClient(
            (_) async => http.Response.bytes(
              utf8.encode(
                jsonEncode({
                  'answer': 'زجاجة ماء أمامك.',
                  'language': 'ar',
                  'evidence': [
                    {
                      'frame_id': 59,
                      'timestamp': '2026-11-21T15:01:00+02:00',
                      'similarity': 0.91,
                    },
                  ],
                  'uncertain': false,
                }),
              ),
              200,
              headers: const {
                'content-type': 'application/json; charset=utf-8',
              },
            ),
          ),
        );
      }

      await tester.pumpWidget(
        AnimatedBuilder(
          animation: controller,
          builder: (context, _) => MaterialApp(
            locale: controller.locale,
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: const [
              AppLocalizations.delegate,
              GlobalMaterialLocalizations.delegate,
              cupertino.GlobalCupertinoLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
            ],
            home: Scaffold(
              body: AskAiScreen(
                controller: controller,
                voiceCoordinator: voiceCoordinator,
                wakeWordCoordinator: wakeCoordinator,
                clientFactory: clientFactory,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), 'ماذا أمامي؟');
      await tester.tap(find.widgetWithText(FilledButton, 'اسأل NORYA'));
      await tester.pumpAndSettle();
      expect(find.text('ماذا أمامي؟'), findsOneWidget);
      expect(find.text('زجاجة ماء أمامك.'), findsOneWidget);
      expect(find.textContaining('59'), findsOneWidget);

      await controller.setLocale(const Locale('ar'));
      await tester.pumpAndSettle();
      expect(find.text('ماذا أمامي؟'), findsOneWidget);
      expect(find.text('زجاجة ماء أمامك.'), findsOneWidget);

      await controller.setLocale(const Locale('en'));
      await tester.pumpAndSettle();
      expect(
        tester.widget<TextField>(find.byType(TextField)).controller?.text,
        isEmpty,
      );
      expect(find.text('زجاجة ماء أمامك.'), findsNothing);
      expect(find.textContaining('2026-11-21T15:01:00+02:00'), findsNothing);

      await wakeCoordinator.shutdown();
      await voiceCoordinator.shutdown();
    },
  );

  testWidgets(
    'live question clears on language change without stopping camera',
    (tester) async {
      final controller = await _createController();
      await controller.setLocale(const Locale('ar'));
      final cameraController = _FakeLiveCameraController();
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: _WidgetSpeechRecognizer(),
        synthesizer: _WidgetSpeechSynthesizer(),
      );

      await tester.pumpWidget(
        MultimediaAiApp(
          controller: controller,
          liveCameraController: cameraController,
          voiceCoordinator: voiceCoordinator,
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byType(NavigationDestination).at(1));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('تشغيل الكاميرا'));
      await tester.tap(find.text('تشغيل الكاميرا'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('liveQuestionField')),
        'ماذا أمامي؟',
      );
      await tester.ensureVisible(find.text('اسأل عن هذا المشهد'));
      await tester.tap(find.text('اسأل عن هذا المشهد'));
      await tester.pumpAndSettle();
      expect(find.text('زجاجة ماء أمامك.'), findsOneWidget);

      await controller.setLocale(const Locale('ar'));
      await tester.pumpAndSettle();
      expect(find.text('زجاجة ماء أمامك.'), findsOneWidget);
      expect(cameraController.state, LiveCameraState.streaming);

      await tester.tap(find.byType(NavigationDestination).at(4));
      await tester.pumpAndSettle();
      await tester.tap(find.text('الإنجليزية'));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(NavigationDestination).at(1));
      await tester.pumpAndSettle();

      final field = tester.widget<TextField>(
        find.byKey(const Key('liveQuestionField')),
      );
      expect(field.controller?.text, isEmpty);
      expect(find.text('زجاجة ماء أمامك.'), findsNothing);
      expect(cameraController.state, LiveCameraState.streaming);
      expect(cameraController.stopCount, 0);
      expect(cameraController.clearQuestionCount, 1);

      await voiceCoordinator.shutdown();
    },
  );

  testWidgets('live camera shows localized reconnecting state', (tester) async {
    final controller = await _createController();
    final cameraController = _FakeLiveCameraController();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: _WidgetSpeechRecognizer(),
      synthesizer: _WidgetSpeechSynthesizer(),
    );

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: cameraController,
        voiceCoordinator: voiceCoordinator,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();

    cameraController.setReconnecting();
    await tester.pumpAndSettle();

    expect(
      find.text('The live connection was interrupted. Reconnecting…'),
      findsOneWidget,
    );
    expect(find.text('Stop camera'), findsOneWidget);
    await voiceCoordinator.shutdown();
  });

  testWidgets('live microphone submits and speaks without the Ask button', (
    tester,
  ) async {
    final controller = await _createController();
    final cameraController = _FakeLiveCameraController();
    final recognizer = _WidgetSpeechRecognizer();
    final synthesizer = _WidgetSpeechSynthesizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: synthesizer,
    );

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: cameraController,
        voiceCoordinator: voiceCoordinator,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Start camera'));
    await tester.tap(find.text('Start camera'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(
      find.byKey(const Key('liveCameraAskVoiceButton')),
    );
    await tester.tap(find.byKey(const Key('liveCameraAskVoiceButton')));
    await tester.pumpAndSettle();
    expect(
      find.text('NORYA is listening. Speak your question now.'),
      findsOneWidget,
    );

    recognizer.emit(
      const RecognizedSpeech(text: 'What am I looking at?', isFinal: true),
    );
    await tester.pumpAndSettle();

    expect(find.text('A bottle is visible.'), findsOneWidget);
    expect(synthesizer.spokenTexts, ['A bottle is visible.']);
    expect(cameraController.questions, ['What am I looking at?']);

    await voiceCoordinator.shutdown();
  });

  testWidgets('genuine speech failure displays an error', (tester) async {
    final controller = await _createController();
    await controller.setBackendAddress('http://192.168.1.20:8000');
    final recognizer = _WidgetSpeechRecognizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: _WidgetSpeechSynthesizer(),
    );

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        voiceCoordinator: voiceCoordinator,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(2));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('historicalAskVoiceButton')));
    await tester.pumpAndSettle();

    recognizer.emitError('speech_not_recognized');
    await tester.pumpAndSettle();

    expect(voiceCoordinator.state, VoiceInteractionState.error);
    expect(voiceCoordinator.errorCode, 'speech_not_recognized');
    expect(
      find.text('No speech was recognized. Tap the microphone and try again.'),
      findsOneWidget,
    );
    await voiceCoordinator.shutdown();
  });

  testWidgets('historical Ask keeps manual and accessible voice controls', (
    tester,
  ) async {
    final controller = await _createController();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: _WidgetSpeechRecognizer(),
      synthesizer: _WidgetSpeechSynthesizer(),
    );

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        voiceCoordinator: voiceCoordinator,
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(2));
    await tester.pumpAndSettle();

    expect(find.byType(TextField), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Ask NORYA'), findsOneWidget);
    expect(find.byKey(const Key('historicalAskVoiceButton')), findsOneWidget);

    await voiceCoordinator.shutdown();
  });

  testWidgets(
    'Settings language controls live requests, recognition, and TTS',
    (tester) async {
      final controller = await _createController();
      final cameraController = _FakeLiveCameraController();
      final recognizer = _WidgetSpeechRecognizer();
      final synthesizer = _WidgetSpeechSynthesizer();
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: recognizer,
        synthesizer: synthesizer,
      );
      final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'ar');

      await tester.pumpWidget(
        MultimediaAiApp(
          controller: controller,
          liveCameraController: cameraController,
          voiceCoordinator: voiceCoordinator,
          wakeWordCoordinator: wakeCoordinator,
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byType(NavigationDestination).at(4));
      await tester.pumpAndSettle();
      await tester.tap(find.text('French'));
      await tester.pumpAndSettle();

      expect(controller.locale.languageCode, 'fr');
      await tester.tap(find.byType(NavigationDestination).at(1));
      await tester.pumpAndSettle();
      expect(find.byType(DropdownButtonFormField<String>), findsNothing);

      await tester.ensureVisible(find.text('Démarrer la caméra'));
      await tester.tap(find.text('Démarrer la caméra'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const Key('liveQuestionField')),
        'Que voyez-vous ?',
      );
      await tester.ensureVisible(find.text('Interroger cette vue'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Interroger cette vue'));
      await tester.pumpAndSettle();

      expect(cameraController.languages, ['fr']);
      await tester.ensureVisible(
        find.byKey(const Key('liveCameraAskVoiceButton')),
      );
      await tester.tap(find.byKey(const Key('liveCameraAskVoiceButton')));
      await tester.pumpAndSettle();
      expect(recognizer.lastLocaleId, 'fr-FR');

      recognizer.emit(
        const RecognizedSpeech(text: 'Que voyez-vous ?', isFinal: true),
      );
      await tester.pumpAndSettle();

      expect(cameraController.languages, ['fr', 'fr']);
      expect(synthesizer.lastVoiceIdentifier, 'french');
      await wakeCoordinator.shutdown();
      await voiceCoordinator.shutdown();
    },
  );

  testWidgets(
    'Settings language controls historical manual and voice requests',
    (tester) async {
      final controller = await _createController();
      await controller.setLocale(const Locale('ar'));
      await controller.setBackendAddress('http://192.168.1.20:8000');
      final requestLanguages = <String>[];
      final recognizer = _WidgetSpeechRecognizer();
      final synthesizer = _WidgetSpeechSynthesizer();
      final voiceCoordinator = VoiceInteractionCoordinator(
        recognizer: recognizer,
        synthesizer: synthesizer,
      );
      final wakeCoordinator = _createWakeCoordinator(voiceCoordinator, 'ar');

      FastApiClient clientFactory(String baseUrl) {
        return FastApiClient(
          baseUrl: baseUrl,
          client: MockClient((request) async {
            requestLanguages.add(
              (jsonDecode(request.body) as Map<String, dynamic>)['language']
                  as String,
            );
            return http.Response.bytes(
              utf8.encode(
                jsonEncode({
                  'answer': 'زجاجة ماء أمامك.',
                  'language': 'ar',
                  'evidence': <Object>[],
                  'uncertain': false,
                }),
              ),
              200,
              headers: const {
                'content-type': 'application/json; charset=utf-8',
              },
            );
          }),
        );
      }

      await tester.pumpWidget(
        MaterialApp(
          locale: controller.locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            cupertino.GlobalCupertinoLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
          ],
          home: Scaffold(
            body: AskAiScreen(
              controller: controller,
              voiceCoordinator: voiceCoordinator,
              wakeWordCoordinator: wakeCoordinator,
              clientFactory: clientFactory,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(DropdownButtonFormField<String>), findsNothing);
      final questionField = tester.widget<TextField>(find.byType(TextField));
      expect(questionField.textDirection, TextDirection.rtl);
      await tester.enterText(find.byType(TextField), 'ماذا أمامي؟');
      await tester.tap(find.widgetWithText(FilledButton, 'اسأل NORYA'));
      await tester.pumpAndSettle();
      expect(requestLanguages, ['ar']);

      await tester.tap(find.byKey(const Key('historicalAskVoiceButton')));
      await tester.pumpAndSettle();
      expect(recognizer.lastLocaleId, 'ar-LB');
      recognizer.emit(
        const RecognizedSpeech(text: 'ماذا أمامي؟', isFinal: true),
      );
      await tester.pumpAndSettle();

      expect(requestLanguages, ['ar', 'ar']);
      expect(synthesizer.lastVoiceIdentifier, 'arabic');
      await wakeCoordinator.shutdown();
      await voiceCoordinator.shutdown();
    },
  );
}

class _FakeLiveCameraController extends ChangeNotifier
    implements LiveCameraController {
  LiveCameraState _state = LiveCameraState.idle;
  LiveQuestionResponse? _questionResponse;
  final questions = <String>[];
  final languages = <String>[];
  int stopCount = 0;
  int clearQuestionCount = 0;
  bool _proactiveObservationsEnabled = false;
  ProactiveObservationHandler? observationListener;

  @override
  bool get canStart => _state == LiveCameraState.idle;

  @override
  bool get canStop =>
      _state == LiveCameraState.streaming ||
      _state == LiveCameraState.reconnecting;

  @override
  bool get canAskQuestion =>
      _state == LiveCameraState.streaming && !questionLoading;

  @override
  String? get errorCode => null;

  @override
  bool get hasPreview => false;

  @override
  String? get questionErrorCode => null;

  @override
  bool get proactiveObservationsActive =>
      _proactiveObservationsEnabled && _state == LiveCameraState.streaming;

  @override
  bool get proactiveObservationsEnabled => _proactiveObservationsEnabled;

  @override
  String? get proactiveObservationsErrorCode => null;

  @override
  bool get questionLoading => false;

  @override
  LiveQuestionResponse? get questionResponse => _questionResponse;

  @override
  RTCVideoRenderer? get renderer => null;

  @override
  LiveCameraState get state => _state;

  @override
  Future<void> initialize() async {}

  @override
  void setProactiveObservationListener(ProactiveObservationHandler? listener) {
    observationListener = listener;
  }

  @override
  Future<void> setProactiveObservationsEnabled(bool enabled) async {
    _proactiveObservationsEnabled = enabled;
    notifyListeners();
  }

  @override
  Future<void> askQuestion(String question, String language) async {
    questions.add(question);
    languages.add(language);
    _questionResponse = LiveQuestionResponse(
      answer: switch (language) {
        'fr' => 'Une bouteille est visible.',
        'ar' => 'زجاجة ماء أمامك.',
        _ => 'A bottle is visible.',
      },
      language: language,
      uncertain: false,
      evidence: const LiveQuestionEvidence(
        capturedAt: '2026-11-21T14:14:10+02:00',
        frameId: 60,
      ),
    );
    notifyListeners();
  }

  @override
  void clearQuestion() {
    clearQuestionCount++;
    _questionResponse = null;
    notifyListeners();
  }

  @override
  Future<void> shutdown() async {}

  @override
  Future<void> start() async {
    _state = LiveCameraState.streaming;
    notifyListeners();
  }

  void setReconnecting() {
    _state = LiveCameraState.reconnecting;
    notifyListeners();
  }

  @override
  Future<void> stop() async {
    stopCount++;
    _state = LiveCameraState.idle;
    _questionResponse = null;
    notifyListeners();
  }
}

class _WidgetSpeechRecognizer implements SpeechRecognizerAdapter {
  void Function(RecognizedSpeech result)? _onResult;
  void Function(String errorCode)? _onError;
  String? lastLocaleId;

  @override
  Future<void> initialize() async {}

  @override
  Future<List<RecognitionLocale>> locales() async => const [
    RecognitionLocale(id: 'en-US', name: 'English'),
    RecognitionLocale(id: 'fr-FR', name: 'French'),
    RecognitionLocale(id: 'ar-LB', name: 'Arabic'),
  ];

  @override
  Future<void> listen({
    required String localeId,
    required void Function(RecognizedSpeech result) onResult,
    required void Function(String status) onStatus,
    required void Function(String errorCode) onError,
  }) async {
    lastLocaleId = localeId;
    _onResult = onResult;
    _onError = onError;
  }

  void emit(RecognizedSpeech result) => _onResult?.call(result);

  void emitError(String code) => _onError?.call(code);

  @override
  Future<void> cancel() async {}

  @override
  Future<void> dispose() async {}

  @override
  Future<void> stop() async {}
}

class _WidgetSpeechSynthesizer
    implements SpeechSynthesizerAdapter, SpeechSynthesizerDiagnosticsAdapter {
  final spokenTexts = <String>[];
  String? lastVoiceIdentifier;

  @override
  Future<List<SpeechVoice>> voices() async => const [
    SpeechVoice(identifier: 'english', name: 'English', language: 'en-US'),
    SpeechVoice(identifier: 'french', name: 'French', language: 'fr-FR'),
    SpeechVoice(identifier: 'arabic', name: 'Arabic', language: 'ar-LB'),
  ];

  @override
  Future<SpeechVoiceDiagnostics> diagnostics() async =>
      const SpeechVoiceDiagnostics(
        selectedVoice: SpeechVoice(
          identifier: 'selected-ar-lb',
          name: 'Lebanese Arabic',
          language: 'ar-LB',
          quality: SpeechVoiceQuality.enhanced,
        ),
        arabicVoices: [
          SpeechVoice(
            identifier: 'selected-ar-lb',
            name: 'Lebanese Arabic',
            language: 'ar-LB',
            quality: SpeechVoiceQuality.enhanced,
          ),
        ],
      );

  @override
  Future<String> speak({
    required String text,
    required String voiceIdentifier,
  }) async {
    spokenTexts.add(text);
    lastVoiceIdentifier = voiceIdentifier;
    return 'completed';
  }

  @override
  Future<void> stop() async {}

  @override
  Future<void> dispose() async {}
}
