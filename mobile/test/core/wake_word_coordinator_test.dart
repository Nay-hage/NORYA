import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';
import 'package:multimedia_ai/core/voice/voice_interaction_coordinator.dart';
import 'package:multimedia_ai/core/voice/voice_session_gate.dart';
import 'package:multimedia_ai/core/voice/wake_word_coordinator.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('acknowledges supported languages and returns to standby', () async {
    const cases = [
      ('en', 'Hello', "I'm listening.", 'english-voice'),
      ('fr', 'Bonjour', "Je t'écoute.", 'french-voice'),
      ('ar', 'مرحبا', 'أهلا، عم بسمعك.', 'arabic-voice'),
    ];

    for (final (language, phrase, acknowledgment, voice) in cases) {
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      var cueCount = 0;
      final coordinator = WakeWordCoordinator(
        sessionGate: VoiceSessionGate(),
        language: language,
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async => cueCount++,
        restartDelay: const Duration(days: 1),
      );

      await coordinator.setEnabled(true);
      await _waitFor(() => coordinator.state == WakeWordState.listening);
      expect(recognizer.lastLocaleId?.startsWith(language), isTrue);

      recognizer.emit(RecognizedSpeech(text: phrase, isFinal: false));
      await _flush();
      expect(coordinator.state, WakeWordState.listening);
      expect(synthesizer.spokenTexts, isEmpty);

      recognizer.emit(RecognizedSpeech(text: phrase, isFinal: true));
      await _waitFor(() => coordinator.state == WakeWordState.standby);

      expect(coordinator.recognizedPhrase, phrase);
      expect(cueCount, 1);
      expect(synthesizer.spokenTexts, [acknowledgment]);
      expect(synthesizer.lastVoiceIdentifier, voice);
      await coordinator.shutdown();
    }
  });

  test('changing the selected language restarts with the new locale', () async {
    final recognizer = _FakeRecognizer();
    final coordinator = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'ar',
      recognizer: recognizer,
      synthesizer: _FakeSynthesizer(),
      confirmationCue: () async {},
      restartDelay: const Duration(milliseconds: 10),
    );

    await coordinator.setEnabled(true);
    await _waitFor(() => recognizer.lastLocaleId == 'ar-LB');
    await coordinator.updateLanguage('fr');
    await _waitFor(() => recognizer.lastLocaleId == 'fr-FR');

    expect(coordinator.language, 'fr');
    expect(recognizer.listenCount, 2);
    await coordinator.shutdown();
  });

  test('Arabic acknowledgment prefers a Lebanese synthesis voice', () async {
    final recognizer = _FakeRecognizer();
    final synthesizer = _FakeSynthesizer()
      ..availableVoices = const [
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
    final coordinator = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'ar',
      recognizer: recognizer,
      synthesizer: synthesizer,
      confirmationCue: () async {},
      restartDelay: const Duration(days: 1),
    );

    await coordinator.setEnabled(true);
    await _waitFor(() => coordinator.state == WakeWordState.listening);
    recognizer.emit(const RecognizedSpeech(text: 'مرحبا', isFinal: true));
    await _waitFor(() => coordinator.state == WakeWordState.standby);

    expect(synthesizer.lastVoiceIdentifier, 'standard-ar-lb');
    await coordinator.shutdown();
  });

  test(
    'normal recognition completion restarts after a bounded delay',
    () async {
      final recognizer = _FakeRecognizer();
      final coordinator = WakeWordCoordinator(
        sessionGate: VoiceSessionGate(),
        language: 'en',
        recognizer: recognizer,
        synthesizer: _FakeSynthesizer(),
        confirmationCue: () async {},
        restartDelay: const Duration(milliseconds: 10),
      );

      await coordinator.setEnabled(true);
      await _waitFor(() => recognizer.listenCount == 1);
      recognizer.emitStatus('done');
      await _waitFor(() => recognizer.listenCount == 2);

      expect(coordinator.state, WakeWordState.listening);
      await coordinator.shutdown();
    },
  );

  test(
    'tap to talk preempts wake listening and wake resumes afterward',
    () async {
      final gate = VoiceSessionGate();
      final wakeRecognizer = _FakeRecognizer();
      final wake = WakeWordCoordinator(
        sessionGate: gate,
        language: 'en',
        recognizer: wakeRecognizer,
        synthesizer: _FakeSynthesizer(),
        confirmationCue: () async {},
        restartDelay: const Duration(milliseconds: 10),
      );
      final questionRecognizer = _FakeRecognizer();
      final voice = VoiceInteractionCoordinator(
        sessionGate: gate,
        recognizer: questionRecognizer,
        synthesizer: _FakeSynthesizer(),
      );

      await wake.setEnabled(true);
      await _waitFor(() => wake.state == WakeWordState.listening);
      await voice.startQuestion(
        owner: 'historical',
        language: 'en',
        onTranscript: (_) {},
        onSubmit: (_, _) async => null,
      );

      expect(wakeRecognizer.cancelCount, greaterThan(0));
      expect(wake.state, WakeWordState.standby);
      expect(voice.state, VoiceInteractionState.listening);
      expect(questionRecognizer.listenCount, 1);

      await voice.cancel();
      await _waitFor(() => wakeRecognizer.listenCount == 2);
      expect(wake.state, WakeWordState.listening);

      await wake.shutdown();
      await voice.shutdown();
    },
  );

  test(
    'shared iOS voice adapters return callbacks to wake listening',
    () async {
      final gate = VoiceSessionGate();
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      final wake = WakeWordCoordinator(
        sessionGate: gate,
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        disposeAdapters: false,
        restartDelay: const Duration(milliseconds: 10),
      );
      final voice = VoiceInteractionCoordinator(
        sessionGate: gate,
        recognizer: recognizer,
        synthesizer: synthesizer,
      );

      await wake.setEnabled(true);
      await _waitFor(() => recognizer.listenCount == 1);
      await voice.cancel();
      expect(wake.state, WakeWordState.listening);
      expect(recognizer.cancelCount, 0);

      await voice.startQuestion(
        owner: 'historical',
        language: 'en',
        onTranscript: (_) {},
        onSubmit: (_, _) async => null,
      );
      expect(recognizer.listenCount, 2);

      await voice.cancel();
      await _waitFor(() => recognizer.listenCount == 3);
      recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
      await _waitFor(() => synthesizer.spokenTexts.isNotEmpty);

      expect(wake.recognizedPhrase, 'Hello');
      expect(synthesizer.spokenTexts, ["I'm listening."]);
      await wake.shutdown();
      await voice.shutdown();
    },
  );

  test(
    'wake acknowledgment hands off one question and waits for answer',
    () async {
      final gate = VoiceSessionGate();
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      final questions = <String>[];
      final voice = VoiceInteractionCoordinator(
        sessionGate: gate,
        recognizer: recognizer,
        synthesizer: synthesizer,
      );
      final wake = WakeWordCoordinator(
        sessionGate: gate,
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        disposeAdapters: false,
        restartDelay: const Duration(milliseconds: 10),
      );
      wake.registerQuestionHandler(
        HandsFreeQuestionTargets.historical,
        HandsFreeQuestionHandler(
          start: (initialUtterance) => voice.startQuestionAndWait(
            owner: 'historical',
            language: 'en',
            onTranscript: (_) {},
            onSubmit: (question, language) async {
              questions.add(question);
              return const VoiceQuestionAnswer(
                answer: 'A bottle is visible.',
                language: 'en',
              );
            },
            initialQuestion: initialUtterance,
          ),
          cancel: () => voice.cancel(owner: 'historical'),
        ),
      );
      wake.setActiveQuestionTarget(HandsFreeQuestionTargets.historical);

      await wake.setEnabled(true);
      await _waitFor(() => wake.state == WakeWordState.listening);
      recognizer.emit(const RecognizedSpeech(text: 'Hey NORYA', isFinal: true));
      await _waitFor(() => voice.state == VoiceInteractionState.listening);

      expect(questions, isEmpty);
      expect(synthesizer.spokenTexts, ["I'm listening."]);

      recognizer.emit(
        const RecognizedSpeech(text: 'What is in front of me?', isFinal: true),
      );
      await _waitFor(() => questions.length == 1);
      await _waitFor(() => wake.state == WakeWordState.listening);

      expect(questions, ['What is in front of me?']);
      expect(synthesizer.spokenTexts, [
        "I'm listening.",
        'A bottle is visible.',
      ]);
      await wake.shutdown();
      await voice.shutdown();
    },
  );

  test('combined wake phrase forwards only its command remainder', () async {
    final recognizer = _FakeRecognizer();
    final synthesizer = _FakeSynthesizer();
    final wake = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'en',
      recognizer: recognizer,
      synthesizer: synthesizer,
      confirmationCue: () async {},
      disposeAdapters: false,
      restartDelay: const Duration(milliseconds: 10),
    );
    String? initialUtterance;
    wake.registerQuestionHandler(
      HandsFreeQuestionTargets.assistantMemory,
      HandsFreeQuestionHandler(
        start: (value) async => initialUtterance = value,
        cancel: () async {},
      ),
    );
    wake.setActiveQuestionTarget(HandsFreeQuestionTargets.assistantMemory);

    await wake.setEnabled(true);
    await _waitFor(() => wake.state == WakeWordState.listening);
    recognizer.emit(
      const RecognizedSpeech(
        text: 'Hey NORYA, open the live camera',
        isFinal: true,
      ),
    );
    await _waitFor(() => initialUtterance != null);

    expect(initialUtterance, 'open the live camera');
    expect(synthesizer.spokenTexts, ["I'm listening."]);
    await wake.shutdown();
  });

  test(
    'final wake confirmation recovers the latest exact partial command once',
    () async {
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      final wake = WakeWordCoordinator(
        sessionGate: VoiceSessionGate(),
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        disposeAdapters: false,
        restartDelay: const Duration(milliseconds: 10),
      );
      final initialUtterances = <String?>[];
      wake.registerQuestionHandler(
        HandsFreeQuestionTargets.assistantMemory,
        HandsFreeQuestionHandler(
          start: (value) async => initialUtterances.add(value),
          cancel: () async {},
        ),
      );
      wake.setActiveQuestionTarget(HandsFreeQuestionTargets.assistantMemory);

      await wake.setEnabled(true);
      await _waitFor(() => wake.state == WakeWordState.listening);
      recognizer.emit(
        const RecognizedSpeech(
          text: 'Hey NORYA, open the live camera',
          isFinal: false,
        ),
      );
      recognizer.emit(const RecognizedSpeech(text: 'Hey NORYA', isFinal: true));
      recognizer.emit(const RecognizedSpeech(text: 'Hey NORYA', isFinal: true));
      await _waitFor(() => initialUtterances.isNotEmpty);

      expect(initialUtterances, ['open the live camera']);
      expect(synthesizer.spokenTexts, ["I'm listening."]);
      await wake.shutdown();
    },
  );

  test('recovers an exact Lebanese partial camera command once', () async {
    final recognizer = _FakeRecognizer();
    final synthesizer = _FakeSynthesizer();
    final wake = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'ar',
      recognizer: recognizer,
      synthesizer: synthesizer,
      confirmationCue: () async {},
      disposeAdapters: false,
      restartDelay: const Duration(milliseconds: 10),
    );
    final initialUtterances = <String?>[];
    wake.registerQuestionHandler(
      HandsFreeQuestionTargets.assistantMemory,
      HandsFreeQuestionHandler(
        start: (value) async => initialUtterances.add(value),
        cancel: () async {},
      ),
    );
    wake.setActiveQuestionTarget(HandsFreeQuestionTargets.assistantMemory);

    await wake.setEnabled(true);
    await _waitFor(() => wake.state == WakeWordState.listening);
    recognizer.emit(
      const RecognizedSpeech(
        text: 'مرحبا نوريا فيك تفتح الكاميرا',
        isFinal: false,
      ),
    );
    recognizer.emit(const RecognizedSpeech(text: 'مرحبا نوريا', isFinal: true));
    recognizer.emit(const RecognizedSpeech(text: 'مرحبا نوريا', isFinal: true));
    await _waitFor(() => initialUtterances.isNotEmpty);

    expect(initialUtterances, ['فيك تفتح الكاميرا']);
    expect(synthesizer.spokenTexts, ['أهلا، عم بسمعك.']);
    await wake.shutdown();
  });

  test(
    'stale ambiguous and negated partials are never recovered as commands',
    () async {
      const unsafePartials = [
        'Hey NORYA, open the live camera and describe the room',
        'Hey NORYA, do not open the live camera',
        'Hey NORYA, what is near the camera',
      ];

      for (final partial in unsafePartials) {
        final recognizer = _FakeRecognizer();
        final wake = WakeWordCoordinator(
          sessionGate: VoiceSessionGate(),
          language: 'en',
          recognizer: recognizer,
          synthesizer: _FakeSynthesizer(),
          confirmationCue: () async {},
          disposeAdapters: false,
          restartDelay: const Duration(days: 1),
        );
        final initialUtterances = <String?>[];
        wake.registerQuestionHandler(
          HandsFreeQuestionTargets.assistantMemory,
          HandsFreeQuestionHandler(
            start: (value) async => initialUtterances.add(value),
            cancel: () async {},
          ),
        );
        wake.setActiveQuestionTarget(HandsFreeQuestionTargets.assistantMemory);

        await wake.setEnabled(true);
        await _waitFor(() => wake.state == WakeWordState.listening);
        recognizer.emit(
          const RecognizedSpeech(
            text: 'Hey NORYA, open the live camera',
            isFinal: false,
          ),
        );
        recognizer.emit(RecognizedSpeech(text: partial, isFinal: false));
        recognizer.emit(
          const RecognizedSpeech(text: 'Hey NORYA', isFinal: true),
        );
        await _waitFor(() => initialUtterances.isNotEmpty);

        expect(initialUtterances, [null], reason: partial);
        await wake.shutdown();
      }
    },
  );

  test('partial command state does not cross recognition cycles', () async {
    final recognizer = _FakeRecognizer();
    final wake = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'en',
      recognizer: recognizer,
      synthesizer: _FakeSynthesizer(),
      confirmationCue: () async {},
      disposeAdapters: false,
      restartDelay: const Duration(milliseconds: 10),
    );
    final initialUtterances = <String?>[];
    wake.registerQuestionHandler(
      HandsFreeQuestionTargets.assistantMemory,
      HandsFreeQuestionHandler(
        start: (value) async => initialUtterances.add(value),
        cancel: () async {},
      ),
    );
    wake.setActiveQuestionTarget(HandsFreeQuestionTargets.assistantMemory);

    await wake.setEnabled(true);
    await _waitFor(() => wake.state == WakeWordState.listening);
    recognizer.emit(
      const RecognizedSpeech(
        text: 'Hey NORYA, open the live camera',
        isFinal: false,
      ),
    );
    recognizer.emitStatus('done');
    await _waitFor(() => recognizer.listenCount == 2);
    recognizer.emit(const RecognizedSpeech(text: 'Hey NORYA', isFinal: true));
    await _waitFor(() => initialUtterances.isNotEmpty);

    expect(initialUtterances, [null]);
    await wake.shutdown();
  });

  test('question listening and wake restart wait for TTS completion', () async {
    final gate = VoiceSessionGate();
    final recognizer = _FakeRecognizer();
    final synthesizer = _FakeSynthesizer()..holdPlayback = true;
    final voice = VoiceInteractionCoordinator(
      sessionGate: gate,
      recognizer: recognizer,
      synthesizer: synthesizer,
    );
    final wake = WakeWordCoordinator(
      sessionGate: gate,
      language: 'en',
      recognizer: recognizer,
      synthesizer: synthesizer,
      confirmationCue: () async {},
      disposeAdapters: false,
      restartDelay: const Duration(milliseconds: 10),
    );
    wake.registerQuestionHandler(
      HandsFreeQuestionTargets.historical,
      HandsFreeQuestionHandler(
        start: (initialUtterance) => voice.startQuestionAndWait(
          owner: 'historical',
          language: 'en',
          onTranscript: (_) {},
          onSubmit: (_, _) async => const VoiceQuestionAnswer(
            answer: 'A laptop is visible.',
            language: 'en',
          ),
          initialQuestion: initialUtterance,
        ),
        cancel: () => voice.cancel(owner: 'historical'),
      ),
    );
    wake.setActiveQuestionTarget(HandsFreeQuestionTargets.historical);

    await wake.setEnabled(true);
    await _waitFor(() => wake.state == WakeWordState.listening);
    recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
    await _waitFor(() => synthesizer.spokenTexts.length == 1);

    expect(wake.state, WakeWordState.acknowledging);
    expect(voice.state, VoiceInteractionState.idle);
    expect(recognizer.listenCount, 1);

    synthesizer.holdPlayback = false;
    synthesizer.completePlayback();
    await _waitFor(() => voice.state == VoiceInteractionState.listening);

    synthesizer.holdPlayback = true;
    recognizer.emit(
      const RecognizedSpeech(text: 'What is visible?', isFinal: true),
    );
    await _waitFor(() => voice.state == VoiceInteractionState.speaking);

    expect(wake.state, WakeWordState.conversation);
    expect(recognizer.listenCount, 2);

    synthesizer.holdPlayback = false;
    synthesizer.completePlayback();
    await _waitFor(() => wake.state == WakeWordState.listening);

    expect(recognizer.listenCount, 3);
    await wake.shutdown();
    await voice.shutdown();
  });

  test(
    'silence returns to wake standby without submitting a question',
    () async {
      final gate = VoiceSessionGate();
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      var submissions = 0;
      final voice = VoiceInteractionCoordinator(
        sessionGate: gate,
        recognizer: recognizer,
        synthesizer: synthesizer,
      );
      final wake = WakeWordCoordinator(
        sessionGate: gate,
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        disposeAdapters: false,
        restartDelay: const Duration(milliseconds: 10),
      );
      wake.registerQuestionHandler(
        HandsFreeQuestionTargets.historical,
        HandsFreeQuestionHandler(
          start: (initialUtterance) => voice.startQuestionAndWait(
            owner: 'historical',
            language: 'en',
            onTranscript: (_) {},
            onSubmit: (_, _) async {
              submissions++;
              return null;
            },
            initialQuestion: initialUtterance,
          ),
          cancel: () => voice.cancel(owner: 'historical'),
        ),
      );
      wake.setActiveQuestionTarget(HandsFreeQuestionTargets.historical);

      await wake.setEnabled(true);
      await _waitFor(() => wake.state == WakeWordState.listening);
      recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
      await _waitFor(() => voice.state == VoiceInteractionState.listening);
      recognizer.emitError('speech_not_recognized');
      await _waitFor(() => wake.state == WakeWordState.listening);

      expect(submissions, 0);
      expect(voice.errorCode, 'speech_not_recognized');
      await wake.shutdown();
      await voice.shutdown();
    },
  );

  test(
    'disabling during question listening cancels the conversation',
    () async {
      final gate = VoiceSessionGate();
      final recognizer = _FakeRecognizer();
      final synthesizer = _FakeSynthesizer();
      final voice = VoiceInteractionCoordinator(
        sessionGate: gate,
        recognizer: recognizer,
        synthesizer: synthesizer,
      );
      final wake = WakeWordCoordinator(
        sessionGate: gate,
        language: 'en',
        recognizer: recognizer,
        synthesizer: synthesizer,
        confirmationCue: () async {},
        disposeAdapters: false,
        restartDelay: const Duration(milliseconds: 5),
      );
      wake.registerQuestionHandler(
        HandsFreeQuestionTargets.historical,
        HandsFreeQuestionHandler(
          start: (initialUtterance) => voice.startQuestionAndWait(
            owner: 'historical',
            language: 'en',
            onTranscript: (_) {},
            onSubmit: (_, _) async => null,
            initialQuestion: initialUtterance,
          ),
          cancel: () => voice.cancel(owner: 'historical'),
        ),
      );
      wake.setActiveQuestionTarget(HandsFreeQuestionTargets.historical);

      await wake.setEnabled(true);
      await _waitFor(() => wake.state == WakeWordState.listening);
      recognizer.emit(const RecognizedSpeech(text: 'Hello', isFinal: true));
      await _waitFor(() => voice.state == VoiceInteractionState.listening);
      await wake.setEnabled(false);
      await Future<void>.delayed(const Duration(milliseconds: 20));

      expect(wake.state, WakeWordState.disabled);
      expect(voice.state, VoiceInteractionState.idle);
      expect(gate.isAvailable, isTrue);
      await wake.shutdown();
      await voice.shutdown();
    },
  );

  test('backgrounding stops wake listening and resume restarts it', () async {
    final recognizer = _FakeRecognizer();
    final coordinator = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'en',
      recognizer: recognizer,
      synthesizer: _FakeSynthesizer(),
      confirmationCue: () async {},
      restartDelay: const Duration(milliseconds: 10),
    );

    await coordinator.setEnabled(true);
    await _waitFor(() => recognizer.listenCount == 1);
    coordinator.didChangeAppLifecycleState(AppLifecycleState.paused);
    await _waitFor(() => recognizer.cancelCount > 0);
    await Future<void>.delayed(const Duration(milliseconds: 30));

    expect(coordinator.state, WakeWordState.standby);
    expect(recognizer.listenCount, 1);

    coordinator.didChangeAppLifecycleState(AppLifecycleState.resumed);
    await _waitFor(() => recognizer.listenCount == 2);
    expect(coordinator.state, WakeWordState.listening);
    await coordinator.shutdown();
  });

  test('recognition errors remain visible and do not busy-loop', () async {
    final recognizer = _FakeRecognizer();
    final coordinator = WakeWordCoordinator(
      sessionGate: VoiceSessionGate(),
      language: 'en',
      recognizer: recognizer,
      synthesizer: _FakeSynthesizer(),
      confirmationCue: () async {},
      restartDelay: const Duration(milliseconds: 5),
    );

    await coordinator.setEnabled(true);
    await _waitFor(() => coordinator.state == WakeWordState.listening);
    recognizer.emitError('speech_network_unavailable');
    await _flush();
    await Future<void>.delayed(const Duration(milliseconds: 20));

    expect(coordinator.state, WakeWordState.error);
    expect(coordinator.errorCode, 'speech_network_unavailable');
    expect(recognizer.listenCount, 1);
    await coordinator.shutdown();
  });

  test('disabling hands free mode releases recognition resources', () async {
    final gate = VoiceSessionGate();
    final recognizer = _FakeRecognizer();
    final coordinator = WakeWordCoordinator(
      sessionGate: gate,
      language: 'en',
      recognizer: recognizer,
      synthesizer: _FakeSynthesizer(),
      confirmationCue: () async {},
      restartDelay: const Duration(milliseconds: 5),
    );

    await coordinator.setEnabled(true);
    await _waitFor(() => coordinator.state == WakeWordState.listening);
    await coordinator.setEnabled(false);
    await Future<void>.delayed(const Duration(milliseconds: 20));

    expect(coordinator.state, WakeWordState.disabled);
    expect(recognizer.cancelCount, greaterThan(0));
    expect(recognizer.listenCount, 1);
    expect(gate.isAvailable, isTrue);
    await coordinator.shutdown();
  });
}

Future<void> _flush() async {
  await Future<void>.delayed(Duration.zero);
  await Future<void>.delayed(Duration.zero);
}

Future<void> _waitFor(bool Function() condition) async {
  for (var i = 0; i < 100 && !condition(); i++) {
    await Future<void>.delayed(const Duration(milliseconds: 2));
  }
  expect(condition(), isTrue);
}

class _FakeRecognizer implements SpeechRecognizerAdapter {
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
  int cancelCount = 0;
  int stopCount = 0;

  @override
  Future<void> initialize() async {}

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
  Future<void> cancel() async => cancelCount++;

  @override
  Future<void> stop() async => stopCount++;

  @override
  Future<void> dispose() async {}
}

class _FakeSynthesizer implements SpeechSynthesizerAdapter {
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
    if (holdPlayback) {
      _playback = Completer<String>();
      return _playback!.future;
    }
    return 'completed';
  }

  void completePlayback() {
    final playback = _playback;
    if (playback != null && !playback.isCompleted) {
      playback.complete('completed');
    }
    _playback = null;
  }

  @override
  Future<void> stop() async {
    stopCount++;
    final playback = _playback;
    if (playback != null && !playback.isCompleted) {
      playback.complete('interrupted');
    }
    _playback = null;
  }

  @override
  Future<void> dispose() async {}
}
