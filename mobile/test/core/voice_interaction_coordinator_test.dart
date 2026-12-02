import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';
import 'package:multimedia_ai/core/voice/voice_interaction_coordinator.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late _FakeSpeechRecognizer recognizer;
  late _FakeSpeechSynthesizer synthesizer;
  late VoiceInteractionCoordinator coordinator;

  setUp(() {
    recognizer = _FakeSpeechRecognizer();
    synthesizer = _FakeSpeechSynthesizer();
    coordinator = VoiceInteractionCoordinator(
      recognizer: recognizer,
      synthesizer: synthesizer,
    );
  });

  tearDown(() async {
    await coordinator.shutdown();
  });

  test(
    'final speech submits once and reads the answer automatically',
    () async {
      var transcript = '';
      var submissions = 0;

      await coordinator.startQuestion(
        owner: 'historical',
        language: 'ar',
        onTranscript: (value) => transcript = value,
        onSubmit: (question, language) async {
          submissions++;
          expect(question, 'ماذا أمامي؟');
          expect(language, 'ar');
          return const VoiceQuestionAnswer(
            answer:
                'في صورة محفوظة، زجاجة ماء أمامك، تم التقاطها في '
                '2026-11-21T15:01:00+02:00. رقم الإطار: 59.',
            language: 'ar',
          );
        },
      );

      expect(recognizer.lastLocaleId, 'ar-LB');
      recognizer.emit(const RecognizedSpeech(text: 'ماذا', isFinal: false));
      expect(transcript, 'ماذا');

      recognizer.emit(
        const RecognizedSpeech(text: 'ماذا أمامي؟', isFinal: true),
      );
      recognizer.emit(
        const RecognizedSpeech(text: 'ماذا أمامي؟', isFinal: true),
      );
      await _flush();

      expect(submissions, 1);
      expect(synthesizer.spokenTexts, [
        'زجاجة ماء أمامك، تم التقاطها بتاريخ ٢١ نوفمبر ٢٠٢٦ الساعة ٣:٠١ مساءً.',
      ]);
      expect(synthesizer.lastVoiceIdentifier, 'arabic-voice');
    },
  );

  test(
    'initial wake utterance bypasses a second recognition session',
    () async {
      var transcript = '';
      var submissions = 0;

      await coordinator.startQuestionAndWait(
        owner: 'hands-free',
        language: 'en',
        initialQuestion: 'open the live camera',
        onTranscript: (value) => transcript = value,
        onSubmit: (question, language) async {
          submissions++;
          expect(question, 'open the live camera');
          expect(language, 'en');
          return const VoiceQuestionAnswer(
            answer: 'The live camera is ready.',
            language: 'en',
          );
        },
      );

      expect(transcript, 'open the live camera');
      expect(submissions, 1);
      expect(recognizer.listenCount, 0);
      expect(synthesizer.spokenTexts, ['The live camera is ready.']);
      expect(coordinator.state, VoiceInteractionState.idle);
    },
  );

  test('prefers a Lebanese Arabic synthesis voice', () async {
    synthesizer.availableVoices = const [
      SpeechVoice(
        identifier: 'standard-ar-lb',
        name: 'Standard Lebanese Arabic',
        language: 'ar-LB',
      ),
      SpeechVoice(
        identifier: 'premium-ar-sa',
        name: 'Premium Saudi Arabic',
        language: 'ar-SA',
        quality: SpeechVoiceQuality.premium,
      ),
    ];

    await coordinator.startQuestionAndWait(
      owner: 'hands-free',
      language: 'ar',
      initialQuestion: 'ماذا أمامي؟',
      onTranscript: (_) {},
      onSubmit: (_, _) async => const VoiceQuestionAnswer(
        answer: 'توجد زجاجة أمامك.',
        language: 'ar',
      ),
    );

    expect(synthesizer.lastVoiceIdentifier, 'standard-ar-lb');
  });

  test(
    'normal completion before a delayed final result never exposes an error',
    () async {
      final observedStates = <VoiceInteractionState>[];
      var transcript = '';
      var submissions = 0;
      coordinator.addListener(() => observedStates.add(coordinator.state));

      await coordinator.startQuestion(
        owner: 'historical',
        language: 'en',
        onTranscript: (value) => transcript = value,
        onSubmit: (question, language) async {
          submissions++;
          return const VoiceQuestionAnswer(
            answer: 'A bottle is visible.',
            language: 'en',
          );
        },
      );

      recognizer.emit(
        const RecognizedSpeech(text: 'What is this', isFinal: false),
      );
      recognizer.emitStatus('notListening');
      await Future<void>.delayed(const Duration(milliseconds: 400));

      expect(transcript, 'What is this');
      expect(submissions, 0);
      expect(observedStates, isNot(contains(VoiceInteractionState.error)));

      recognizer.emit(
        const RecognizedSpeech(text: 'What is this?', isFinal: true),
      );
      await _flush();

      expect(submissions, 1);
      expect(observedStates, isNot(contains(VoiceInteractionState.error)));
      expect(coordinator.state, VoiceInteractionState.idle);
    },
  );

  test(
    'formats spoken capture times using the selected app language',
    () async {
      await coordinator.startQuestion(
        owner: 'historical',
        language: 'fr',
        onTranscript: (_) {},
        onSubmit: (_, _) async => const VoiceQuestionAnswer(
          answer: 'Image capturée à 15:01:03.621670.',
          language: 'en',
        ),
      );

      recognizer.emit(
        const RecognizedSpeech(text: 'Qu’est-ce que je vois ?', isFinal: true),
      );
      await _flush();

      expect(synthesizer.spokenTexts, ['Image capturée à 15:01.']);
      expect(synthesizer.lastVoiceIdentifier, 'french-voice');
    },
  );

  test('genuine recognition failure remains an error', () async {
    var transcript = '';
    var submissions = 0;

    await coordinator.startQuestion(
      owner: 'historical',
      language: 'en',
      onTranscript: (value) => transcript = value,
      onSubmit: (question, language) async {
        submissions++;
        return null;
      },
    );

    recognizer.emitError('speech_not_recognized');
    await _flush();

    expect(transcript, isEmpty);
    expect(submissions, 0);
    expect(coordinator.state, VoiceInteractionState.error);
    expect(coordinator.errorCode, 'speech_not_recognized');
  });

  test(
    'screen-owned submission errors do not produce a second generic error',
    () async {
      for (final language in const ['en', 'fr', 'ar']) {
        final completion = coordinator.startQuestionAndWait(
          owner: 'live-$language',
          language: language,
          onTranscript: (_) {},
          onSubmit: (_, _) async => null,
          submissionErrorCode: () => 'camera_not_ready',
        );
        await _flush();
        recognizer.emit(
          const RecognizedSpeech(text: 'question', isFinal: true),
        );
        await completion;

        expect(coordinator.state, VoiceInteractionState.idle);
        expect(coordinator.errorCode, isNull);
        expect(synthesizer.spokenTexts, isEmpty);
      }
    },
  );

  test(
    'unhandled submission failures retain the generic voice error',
    () async {
      await coordinator.startQuestion(
        owner: 'historical',
        language: 'en',
        onTranscript: (_) {},
        onSubmit: (_, _) async => null,
      );
      recognizer.emit(
        const RecognizedSpeech(text: 'What is visible?', isFinal: true),
      );
      await _flush();

      expect(coordinator.state, VoiceInteractionState.error);
      expect(coordinator.errorCode, 'voice_submission_failed');
    },
  );

  test('starting another question interrupts spoken playback', () async {
    synthesizer.holdPlayback = true;

    await coordinator.startQuestion(
      owner: 'live',
      language: 'en',
      onTranscript: (_) {},
      onSubmit: (_, _) async => const VoiceQuestionAnswer(
        answer: 'A laptop is visible.',
        language: 'en',
      ),
    );
    recognizer.emit(
      const RecognizedSpeech(text: 'What is visible?', isFinal: true),
    );
    await _waitFor(() => coordinator.isSpeaking);

    final restart = coordinator.startQuestion(
      owner: 'live',
      language: 'fr',
      onTranscript: (_) {},
      onSubmit: (_, _) async => null,
    );
    await restart;

    expect(synthesizer.stopCount, greaterThan(0));
    expect(coordinator.state, VoiceInteractionState.listening);
    expect(recognizer.lastLocaleId, 'fr-FR');
  });

  test('callbacks from a cancelled listen session are ignored', () async {
    var submissions = 0;
    await coordinator.startQuestion(
      owner: 'live',
      language: 'en',
      onTranscript: (_) {},
      onSubmit: (_, _) async {
        submissions++;
        return null;
      },
    );
    final oldResult = recognizer.onResult!;

    await coordinator.cancel(owner: 'live');
    oldResult(const RecognizedSpeech(text: 'stale question', isFinal: true));
    await _flush();

    expect(submissions, 0);
    expect(coordinator.state, VoiceInteractionState.idle);
  });

  test(
    'unavailable selected language fails without using another locale',
    () async {
      recognizer.availableLocales = const [
        RecognitionLocale(id: 'en-US', name: 'English'),
      ];

      await coordinator.startQuestion(
        owner: 'historical',
        language: 'fr',
        onTranscript: (_) {},
        onSubmit: (_, _) async => null,
      );

      expect(coordinator.state, VoiceInteractionState.error);
      expect(coordinator.errorCode, 'speech_language_unavailable');
      expect(recognizer.listenCount, 0);
    },
  );

  test('permission denial is exposed as an accessible error state', () async {
    recognizer.initializationError = const VoiceAdapterException(
      'microphone_permission_denied',
    );

    await coordinator.startQuestion(
      owner: 'historical',
      language: 'en',
      onTranscript: (_) {},
      onSubmit: (_, _) async => null,
    );

    expect(coordinator.state, VoiceInteractionState.error);
    expect(coordinator.errorCode, 'microphone_permission_denied');
    expect(recognizer.listenCount, 0);
  });
}

Future<void> _flush() async {
  await Future<void>.delayed(Duration.zero);
  await Future<void>.delayed(Duration.zero);
}

Future<void> _waitFor(bool Function() condition) async {
  for (var i = 0; i < 20 && !condition(); i++) {
    await _flush();
  }
  expect(condition(), isTrue);
}

class _FakeSpeechRecognizer implements SpeechRecognizerAdapter {
  List<RecognitionLocale> availableLocales = const [
    RecognitionLocale(id: 'en-US', name: 'English'),
    RecognitionLocale(id: 'fr-FR', name: 'French'),
    RecognitionLocale(id: 'ar-LB', name: 'Arabic'),
  ];
  void Function(RecognizedSpeech result)? onResult;
  void Function(String status)? onStatus;
  void Function(String errorCode)? onError;
  String? lastLocaleId;
  int listenCount = 0;
  VoiceAdapterException? initializationError;

  @override
  Future<void> initialize() async {
    if (initializationError case final error?) throw error;
  }

  @override
  Future<List<RecognitionLocale>> locales() async => availableLocales;

  @override
  Future<void> listen({
    required String localeId,
    required void Function(RecognizedSpeech result) onResult,
    required void Function(String status) onStatus,
    required void Function(String errorCode) onError,
  }) async {
    listenCount++;
    lastLocaleId = localeId;
    this.onResult = onResult;
    this.onStatus = onStatus;
    this.onError = onError;
  }

  void emit(RecognizedSpeech result) => onResult?.call(result);

  void emitStatus(String status) => onStatus?.call(status);

  void emitError(String code) => onError?.call(code);

  @override
  Future<void> cancel() async {}

  @override
  Future<void> stop() async {}

  @override
  Future<void> dispose() async {}
}

class _FakeSpeechSynthesizer implements SpeechSynthesizerAdapter {
  final spokenTexts = <String>[];
  List<SpeechVoice> availableVoices = const [
    SpeechVoice(
      identifier: 'english-voice',
      name: 'English',
      language: 'en-US',
    ),
    SpeechVoice(identifier: 'french-voice', name: 'French', language: 'fr-FR'),
    SpeechVoice(identifier: 'arabic-voice', name: 'Arabic', language: 'ar-LB'),
  ];
  String? lastVoiceIdentifier;
  int stopCount = 0;
  bool holdPlayback = false;
  Completer<String>? _playback;

  @override
  Future<List<SpeechVoice>> voices() async => availableVoices;

  @override
  Future<String> speak({
    required String text,
    required String voiceIdentifier,
  }) async {
    spokenTexts.add(text);
    lastVoiceIdentifier = voiceIdentifier;
    if (!holdPlayback) return 'completed';
    _playback = Completer<String>();
    return _playback!.future;
  }

  @override
  Future<void> stop() async {
    stopCount++;
    if (_playback case final playback? when !playback.isCompleted) {
      playback.complete('interrupted');
    }
    _playback = null;
  }

  @override
  Future<void> dispose() async {}
}
