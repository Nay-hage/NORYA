import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:multimedia_ai/app/app_controller.dart';
import 'package:multimedia_ai/core/api/ask_models.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';
import 'package:multimedia_ai/core/voice/voice_interaction_coordinator.dart';
import 'package:multimedia_ai/core/voice/wake_word_coordinator.dart';
import 'package:multimedia_ai/features/ask_ai/data/historical_ask_service.dart';
import 'package:multimedia_ai/features/hands_free/presentation/hands_free_assistant_controller.dart';
import 'package:multimedia_ai/features/history/data/history_repository.dart';
import 'package:multimedia_ai/features/live_camera/data/live_question_models.dart';
import 'package:multimedia_ai/features/live_camera/presentation/live_camera_view_model.dart';
import 'package:multimedia_ai/features/settings/data/settings_repository.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() => SharedPreferences.setMockInitialValues({}));

  test(
    'memory mode completes a wake question with historical retrieval',
    () async {
      final fixture = await _Fixture.create();

      await fixture.controller.start();
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hello', isFinal: true),
      );
      await _waitFor(
        () => fixture.voiceCoordinator.state == VoiceInteractionState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'What did I see?', isFinal: true),
      );
      await _waitFor(() => fixture.controller.answer != null);
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      expect(fixture.memoryService.questions, ['What did I see?']);
      expect(fixture.camera.questions, isEmpty);
      expect(fixture.controller.question, 'What did I see?');
      expect(fixture.controller.answer, 'A bottle is visible.');
      expect(fixture.synthesizer.spokenTexts, [
        "I'm listening.",
        'A bottle is visible.',
      ]);

      await fixture.dispose();
    },
  );

  test(
    'live mode owns the camera and never uses historical retrieval',
    () async {
      final fixture = await _Fixture.create();

      await fixture.controller.setMode(HandsFreeAssistantMode.live);
      await fixture.controller.start();
      expect(fixture.camera.startCount, 1);
      expect(fixture.camera.state, LiveCameraState.streaming);
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hey NORYA', isFinal: true),
      );
      await _waitFor(
        () => fixture.voiceCoordinator.state == VoiceInteractionState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'What is here?', isFinal: true),
      );
      await _waitFor(() => fixture.controller.answer != null);

      expect(fixture.camera.questions, ['What is here?']);
      expect(fixture.memoryService.questions, isEmpty);
      expect(fixture.controller.answer, 'A live bottle is visible.');

      await fixture.controller.setMode(HandsFreeAssistantMode.memory);
      expect(fixture.camera.stopCount, 1);
      expect(fixture.camera.state, LiveCameraState.idle);
      expect(fixture.controller.running, isFalse);

      await fixture.dispose();
    },
  );

  test(
    'language changes clear the transcript without restarting camera',
    () async {
      final fixture = await _Fixture.create();

      await fixture.controller.setMode(HandsFreeAssistantMode.live);
      await fixture.controller.start();
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hello', isFinal: true),
      );
      await _waitFor(
        () => fixture.voiceCoordinator.state == VoiceInteractionState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'What is here?', isFinal: true),
      );
      await _waitFor(() => fixture.controller.answer != null);

      await fixture.appController.setLocale(const Locale('ar'));
      await _flush();

      expect(fixture.controller.languageCode, 'ar');
      expect(fixture.controller.question, isEmpty);
      expect(fixture.controller.answer, isNull);
      expect(fixture.camera.stopCount, 0);
      expect(fixture.camera.state, LiveCameraState.streaming);

      await fixture.dispose();
    },
  );

  test('backgrounding stops wake listening and the live camera', () async {
    final fixture = await _Fixture.create();
    await fixture.controller.setMode(HandsFreeAssistantMode.live);
    await fixture.controller.start();

    fixture.controller.didChangeAppLifecycleState(AppLifecycleState.paused);
    await _waitFor(() => !fixture.controller.running);

    expect(fixture.wakeWordCoordinator.enabled, isFalse);
    expect(fixture.camera.state, LiveCameraState.idle);
    expect(fixture.camera.stopCount, 1);

    await fixture.dispose();
  });

  test('camera permission error can recover by switching to memory', () async {
    final fixture = await _Fixture.create();
    fixture.camera.failStart = true;

    await fixture.controller.setMode(HandsFreeAssistantMode.live);
    await fixture.controller.start();

    expect(fixture.controller.running, isFalse);
    expect(fixture.controller.errorCode, 'camera_permission_denied');

    await fixture.controller.setMode(HandsFreeAssistantMode.memory);
    await fixture.controller.start();

    expect(fixture.controller.running, isTrue);
    expect(fixture.controller.errorCode, isNull);

    await fixture.dispose();
  });

  test('wake recognition error stops safely and can restart', () async {
    final fixture = await _Fixture.create();
    await fixture.controller.setMode(HandsFreeAssistantMode.live);
    await fixture.controller.start();
    await _waitFor(
      () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emitError('speech_network_unavailable');
    await _waitFor(
      () =>
          !fixture.controller.running &&
          fixture.camera.state == LiveCameraState.idle,
    );

    expect(fixture.controller.errorCode, 'speech_network_unavailable');
    expect(fixture.camera.state, LiveCameraState.idle);
    expect(fixture.wakeWordCoordinator.enabled, isFalse);

    await fixture.controller.start();
    await _waitFor(
      () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    expect(fixture.controller.running, isTrue);
    expect(fixture.controller.errorCode, isNull);

    await fixture.dispose();
  });

  test(
    'automatic listening is opt-in when the screen becomes active',
    () async {
      final manualFixture = await _Fixture.create();
      await manualFixture.controller.setScreenActive(true);
      expect(manualFixture.controller.running, isFalse);
      await manualFixture.dispose();

      final automaticFixture = await _Fixture.create(automaticListening: true);
      await automaticFixture.controller.setScreenActive(true);
      await _waitFor(() => automaticFixture.controller.running);
      expect(automaticFixture.wakeWordCoordinator.enabled, isTrue);

      await automaticFixture.controller.setScreenActive(false);
      expect(automaticFixture.controller.running, isFalse);
      expect(automaticFixture.wakeWordCoordinator.enabled, isFalse);
      await automaticFixture.dispose();
    },
  );

  test(
    'automatic listening stops in background and resumes in foreground',
    () async {
      final fixture = await _Fixture.create(automaticListening: true);
      await fixture.controller.setScreenActive(true);
      await _waitFor(() => fixture.controller.running);

      fixture.controller.didChangeAppLifecycleState(AppLifecycleState.paused);
      await _waitFor(() => !fixture.controller.running);
      fixture.controller.didChangeAppLifecycleState(AppLifecycleState.resumed);
      await _waitFor(() => fixture.controller.running);

      expect(fixture.wakeWordCoordinator.enabled, isTrue);
      await fixture.dispose();
    },
  );

  test(
    'confirmed polite camera request stays local instead of using memory',
    () async {
      final fixture = await _Fixture.create();
      await fixture.controller.start();
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hello NORYA', isFinal: true),
      );
      await _waitFor(
        () => fixture.voiceCoordinator.state == VoiceInteractionState.listening,
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(
          text: 'Can you please open the live camera?',
          isFinal: true,
        ),
      );
      await _waitFor(
        () =>
            fixture.camera.state == LiveCameraState.streaming &&
            fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      expect(fixture.controller.mode, HandsFreeAssistantMode.live);
      expect(fixture.camera.startCount, 1);
      expect(fixture.camera.questions, isEmpty);
      expect(fixture.memoryService.questions, isEmpty);
      await fixture.dispose();
    },
  );

  test(
    'combined wake commands control camera locally without provider calls',
    () async {
      final fixture = await _Fixture.create();
      await fixture.controller.start();
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      fixture.recognizer.emit(
        const RecognizedSpeech(
          text: 'Hey NORYA open the live camera',
          isFinal: false,
        ),
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hey NORYA', isFinal: true),
      );
      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'Hey NORYA', isFinal: true),
      );
      await _waitFor(
        () =>
            fixture.controller.mode == HandsFreeAssistantMode.live &&
            fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      expect(fixture.camera.startCount, 1);
      expect(fixture.camera.state, LiveCameraState.streaming);
      expect(fixture.camera.questions, isEmpty);
      expect(fixture.memoryService.questions, isEmpty);

      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'NORYA open memory', isFinal: true),
      );
      await _waitFor(
        () =>
            fixture.controller.mode == HandsFreeAssistantMode.memory &&
            fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      expect(fixture.camera.stopCount, 1);
      expect(fixture.camera.state, LiveCameraState.idle);
      expect(fixture.memoryService.questions, isEmpty);
      await fixture.dispose();
    },
  );

  test('Arabic camera commands use concise standard acknowledgments', () async {
    final fixture = await _Fixture.create();
    await fixture.appController.setLocale(const Locale('ar'));
    await fixture.controller.start();
    await _waitFor(
      () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emit(
      const RecognizedSpeech(text: 'مرحبا نوريا شغل الكاميرا', isFinal: true),
    );
    await _waitFor(
      () =>
          fixture.camera.state == LiveCameraState.streaming &&
          fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emit(
      const RecognizedSpeech(text: 'نوريا وقف الكاميرا', isFinal: true),
    );
    await _waitFor(
      () =>
          fixture.camera.state == LiveCameraState.idle &&
          fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emit(
      const RecognizedSpeech(text: 'نوريا افتح الذاكرة', isFinal: true),
    );
    await _waitFor(
      () =>
          fixture.synthesizer.spokenTexts.contains('الذاكرة جاهزة.') &&
          fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emit(
      const RecognizedSpeech(text: 'نوريا افتح المساعد', isFinal: true),
    );
    await _waitFor(
      () =>
          fixture.synthesizer.spokenTexts.contains('المساعد الصوتي جاهز.') &&
          fixture.wakeWordCoordinator.state == WakeWordState.listening,
    );

    fixture.recognizer.emit(
      const RecognizedSpeech(text: 'نوريا وقف الاستماع', isFinal: true),
    );
    await _waitFor(() => !fixture.controller.running);

    expect(fixture.synthesizer.spokenTexts, contains('فتحت الكاميرا.'));
    expect(
      fixture.synthesizer.spokenTexts,
      contains('سكّرت الكاميرا. الذاكرة جاهزة.'),
    );
    expect(fixture.synthesizer.spokenTexts, contains('الذاكرة جاهزة.'));
    expect(fixture.synthesizer.spokenTexts, contains('المساعد الصوتي جاهز.'));
    expect(fixture.synthesizer.spokenTexts, contains('وقّفت الاستماع.'));
    expect(fixture.memoryService.questions, isEmpty);
    expect(fixture.camera.questions, isEmpty);
    await fixture.dispose();
  });

  test(
    'voice stop command waits for its acknowledgment then stops once',
    () async {
      final fixture = await _Fixture.create();
      await fixture.controller.start();
      await _waitFor(
        () => fixture.wakeWordCoordinator.state == WakeWordState.listening,
      );

      fixture.recognizer.emit(
        const RecognizedSpeech(text: 'NORYA stop listening', isFinal: true),
      );
      await _waitFor(() => !fixture.controller.running);

      expect(fixture.wakeWordCoordinator.enabled, isFalse);
      expect(
        fixture.synthesizer.spokenTexts,
        contains('Hands-Free listening is now off.'),
      );
      await fixture.dispose();
    },
  );
}

class _Fixture {
  _Fixture({
    required this.appController,
    required this.recognizer,
    required this.synthesizer,
    required this.voiceCoordinator,
    required this.wakeWordCoordinator,
    required this.camera,
    required this.memoryService,
    required this.controller,
  });

  final AppController appController;
  final _Recognizer recognizer;
  final _Synthesizer synthesizer;
  final VoiceInteractionCoordinator voiceCoordinator;
  final WakeWordCoordinator wakeWordCoordinator;
  final _CameraController camera;
  final _HistoricalService memoryService;
  final HandsFreeAssistantController controller;

  static Future<_Fixture> create({bool automaticListening = false}) async {
    final preferences = await SharedPreferences.getInstance();
    if (automaticListening) {
      await SettingsRepository(preferences)
          .saveAutomaticHandsFreeListeningEnabled(true);
    }
    final appController = AppController(
      LocalHistoryRepository(preferences),
      SettingsRepository(preferences),
    );
    await appController.initialize();
    await appController.setBackendAddress('http://192.168.1.20:8000');
    final recognizer = _Recognizer();
    final synthesizer = _Synthesizer();
    final voiceCoordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: synthesizer,
    );
    final wakeWordCoordinator = WakeWordCoordinator(
      sessionGate: voiceCoordinator.sessionGate,
      language: 'en',
      recognizer: recognizer,
      synthesizer: synthesizer,
      confirmationCue: () async {},
      disposeAdapters: false,
      restartDelay: const Duration(milliseconds: 10),
    );
    final camera = _CameraController();
    final memoryService = _HistoricalService(appController);
    final controller = HandsFreeAssistantController(
      appController: appController,
      wakeWordCoordinator: wakeWordCoordinator,
      voiceCoordinator: voiceCoordinator,
      cameraController: camera,
      historicalAskService: memoryService,
    );
    return _Fixture(
      appController: appController,
      recognizer: recognizer,
      synthesizer: synthesizer,
      voiceCoordinator: voiceCoordinator,
      wakeWordCoordinator: wakeWordCoordinator,
      camera: camera,
      memoryService: memoryService,
      controller: controller,
    );
  }

  Future<void> dispose() async {
    await controller.shutdown();
    await wakeWordCoordinator.shutdown();
    await voiceCoordinator.shutdown();
  }
}

class _HistoricalService extends HistoricalAskService {
  _HistoricalService(AppController controller) : super(controller: controller);

  final questions = <String>[];

  @override
  Future<AskResponse> ask(String question, String language) async {
    questions.add(question);
    return AskResponse(
      answer: 'A bottle is visible.',
      language: language,
      evidence: const [],
      uncertain: false,
    );
  }
}

class _CameraController extends ChangeNotifier implements LiveCameraController {
  LiveCameraState _state = LiveCameraState.idle;
  LiveQuestionResponse? _response;
  String? _errorCode;
  int startCount = 0;
  int stopCount = 0;
  bool failStart = false;
  final questions = <String>[];
  bool _proactiveObservationsEnabled = false;

  @override
  bool get canAskQuestion => _state == LiveCameraState.streaming;
  @override
  bool get canStart =>
      _state == LiveCameraState.idle || _state == LiveCameraState.error;
  @override
  bool get canStop => _state == LiveCameraState.streaming;
  @override
  String? get errorCode => _errorCode;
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
  LiveQuestionResponse? get questionResponse => _response;
  @override
  RTCVideoRenderer? get renderer => null;
  @override
  LiveCameraState get state => _state;

  @override
  Future<void> askQuestion(String question, String language) async {
    questions.add(question);
    _response = LiveQuestionResponse(
      answer: 'A live bottle is visible.',
      language: language,
      uncertain: false,
      evidence: const LiveQuestionEvidence(
        capturedAt: '2026-11-22T10:00:00+02:00',
      ),
    );
    notifyListeners();
  }

  @override
  void clearQuestion() {
    _response = null;
    notifyListeners();
  }

  @override
  Future<void> initialize() async {}

  @override
  void setProactiveObservationListener(ProactiveObservationHandler? listener) {}

  @override
  Future<void> setProactiveObservationsEnabled(bool enabled) async {
    _proactiveObservationsEnabled = enabled;
    notifyListeners();
  }

  @override
  Future<void> shutdown() async {}

  @override
  Future<void> start() async {
    startCount++;
    if (failStart) {
      _errorCode = 'camera_permission_denied';
      _state = LiveCameraState.error;
    } else {
      _errorCode = null;
      _state = LiveCameraState.streaming;
    }
    notifyListeners();
  }

  @override
  Future<void> stop() async {
    stopCount++;
    _state = LiveCameraState.idle;
    _response = null;
    notifyListeners();
  }
}

class _Recognizer implements SpeechRecognizerAdapter {
  void Function(RecognizedSpeech result)? _onResult;
  void Function(String errorCode)? _onError;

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

class _Synthesizer implements SpeechSynthesizerAdapter {
  final spokenTexts = <String>[];

  @override
  Future<List<SpeechVoice>> voices() async => const [
    SpeechVoice(identifier: 'english', name: 'English', language: 'en-US'),
    SpeechVoice(identifier: 'french', name: 'French', language: 'fr-FR'),
    SpeechVoice(identifier: 'arabic', name: 'Arabic', language: 'ar-LB'),
  ];

  @override
  Future<String> speak({
    required String text,
    required String voiceIdentifier,
  }) async {
    spokenTexts.add(text);
    return 'completed';
  }

  @override
  Future<void> dispose() async {}
  @override
  Future<void> stop() async {}
}

Future<void> _flush() async {
  await Future<void>.delayed(Duration.zero);
  await Future<void>.delayed(Duration.zero);
}

Future<void> _waitFor(bool Function() condition) async {
  for (var i = 0; i < 100 && !condition(); i++) {
    await Future<void>.delayed(const Duration(milliseconds: 5));
  }
  expect(condition(), isTrue);
}
