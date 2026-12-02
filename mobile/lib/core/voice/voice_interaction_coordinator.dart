import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'voice_adapters.dart';
import 'voice_session_gate.dart';
import 'spoken_answer_formatter.dart';

enum VoiceInteractionState { idle, listening, processing, speaking, error }

class VoiceQuestionAnswer {
  const VoiceQuestionAnswer({required this.answer, required this.language});

  final String answer;
  final String language;
}

typedef VoiceQuestionSubmitter = Future<VoiceQuestionAnswer?> Function(
  String question,
  String language,
);
typedef VoiceSubmissionErrorResolver = String? Function();

class VoiceInteractionCoordinator extends ChangeNotifier
    with WidgetsBindingObserver {
  VoiceInteractionCoordinator({
    SpeechRecognizerAdapter? recognizer,
    SpeechSynthesizerAdapter? synthesizer,
    VoiceSessionGate? sessionGate,
  }) : _recognizer = recognizer ?? AppleSpeechRecognizerAdapter(),
       _synthesizer = synthesizer ?? AppleSpeechSynthesizerAdapter(),
       _sessionGate = sessionGate ?? VoiceSessionGate() {
    WidgetsBinding.instance.addObserver(this);
  }

  final SpeechRecognizerAdapter _recognizer;
  final SpeechSynthesizerAdapter _synthesizer;
  final VoiceSessionGate _sessionGate;
  final Object _sessionOwner = Object();

  VoiceInteractionState _state = VoiceInteractionState.idle;
  String? _activeOwner;
  String _transcript = '';
  String? _errorCode;
  int _generation = 0;
  bool _finalHandled = false;
  bool _disposed = false;
  Future<void>? _cancelling;
  Completer<void>? _completion;

  VoiceInteractionState get state => _state;
  String? get activeOwner => _activeOwner;
  String get transcript => _transcript;
  String? get errorCode => _errorCode;
  bool get isListening => _state == VoiceInteractionState.listening;
  bool get isProcessing => _state == VoiceInteractionState.processing;
  bool get isSpeaking => _state == VoiceInteractionState.speaking;
  SpeechRecognizerAdapter get recognizer => _recognizer;
  SpeechSynthesizerAdapter get synthesizer => _synthesizer;
  VoiceSessionGate get sessionGate => _sessionGate;

  bool isActiveFor(String owner) => _activeOwner == owner;

  Future<void> startQuestion({
    required String owner,
    required String language,
    required void Function(String transcript) onTranscript,
    required VoiceQuestionSubmitter onSubmit,
    VoiceSubmissionErrorResolver? submissionErrorCode,
    String? initialQuestion,
  }) {
    return _startQuestion(
      owner: owner,
      language: language,
      onTranscript: onTranscript,
      onSubmit: onSubmit,
      submissionErrorCode: submissionErrorCode,
      initialQuestion: initialQuestion,
      waitForCompletion: false,
    );
  }

  Future<void> startQuestionAndWait({
    required String owner,
    required String language,
    required void Function(String transcript) onTranscript,
    required VoiceQuestionSubmitter onSubmit,
    VoiceSubmissionErrorResolver? submissionErrorCode,
    String? initialQuestion,
  }) {
    return _startQuestion(
      owner: owner,
      language: language,
      onTranscript: onTranscript,
      onSubmit: onSubmit,
      submissionErrorCode: submissionErrorCode,
      initialQuestion: initialQuestion,
      waitForCompletion: true,
    );
  }

  Future<void> _startQuestion({
    required String owner,
    required String language,
    required void Function(String transcript) onTranscript,
    required VoiceQuestionSubmitter onSubmit,
    required VoiceSubmissionErrorResolver? submissionErrorCode,
    required String? initialQuestion,
    required bool waitForCompletion,
  }) async {
    if (_disposed || _state == VoiceInteractionState.processing) return;

    await cancel();
    final acquired = await _sessionGate.acquire(
      _sessionOwner,
      onPreempt: _cancelForPreemption,
      preemptExisting: true,
    );
    if (!acquired || _disposed) return;
    final completion = Completer<void>();
    _completion = completion;
    final generation = ++_generation;
    _activeOwner = owner;
    _transcript = '';
    _errorCode = null;
    _finalHandled = false;
    final preparedQuestion = initialQuestion?.trim() ?? '';
    _transcript = preparedQuestion;
    onTranscript(preparedQuestion);

    try {
      final voice = _selectVoice(await _synthesizer.voices(), language);
      _ensureCurrent(generation);
      if (voice == null) {
        throw const VoiceAdapterException('speech_voice_unavailable');
      }

      if (preparedQuestion.isNotEmpty) {
        await _submitFinal(
          generation: generation,
          question: preparedQuestion,
          language: language,
          voice: voice,
          onSubmit: onSubmit,
          submissionErrorCode: submissionErrorCode,
        );
        if (waitForCompletion) await completion.future;
        return;
      }

      await _recognizer.initialize();
      _ensureCurrent(generation);
      final locale = _selectLocale(await _recognizer.locales(), language);
      _ensureCurrent(generation);
      if (locale == null) {
        throw const VoiceAdapterException('speech_language_unavailable');
      }

      _state = VoiceInteractionState.listening;
      _notify();
      unawaited(_playCue(SystemSoundType.click));

      await _recognizer.listen(
        localeId: locale.id,
        onResult: (result) {
          if (!_isCurrent(generation) || _finalHandled) return;
          final text = result.text.trim();
          if (text.isNotEmpty) {
            _transcript = text;
            onTranscript(text);
            _notify();
          }
          if (result.isFinal && text.isNotEmpty) {
            unawaited(
              _submitFinal(
                generation: generation,
                question: text,
                language: language,
                voice: voice,
                onSubmit: onSubmit,
                submissionErrorCode: submissionErrorCode,
              ),
            );
          }
        },
        // Apple can deliver the final result shortly after `notListening`.
        // Adapter errors remain the authoritative terminal signal so a late
        // final result is not discarded or announced as a false failure.
        onStatus: (_) {},
        onError: (code) {
          if (!_isCurrent(generation) || _finalHandled) return;
          _setError(code);
        },
      );
      if (waitForCompletion) await completion.future;
    } on VoiceAdapterException catch (error) {
      if (_isCurrent(generation)) _setError(error.code);
    } catch (_) {
      if (_isCurrent(generation)) _setError('speech_recognition_failed');
    }
  }

  Future<void> _submitFinal({
    required int generation,
    required String question,
    required String language,
    required SpeechVoice voice,
    required VoiceQuestionSubmitter onSubmit,
    required VoiceSubmissionErrorResolver? submissionErrorCode,
  }) async {
    if (!_isCurrent(generation) || _finalHandled) return;
    _finalHandled = true;
    _state = VoiceInteractionState.processing;
    _notify();
    unawaited(_playCue(SystemSoundType.tick));
    await _recognizer.stop();

    try {
      final response = await onSubmit(question, language);
      if (!_isCurrent(generation)) return;
      if (response == null || response.answer.trim().isEmpty) {
        final specificError = submissionErrorCode?.call();
        if (specificError != null && specificError.isNotEmpty) {
          // The owning screen already exposes this localized, actionable
          // failure. Return to idle instead of adding a second generic live
          // region announcement from the shared voice control.
          _state = VoiceInteractionState.idle;
          _errorCode = null;
          _sessionGate.release(_sessionOwner);
          _notify();
          _finishCompletion();
          return;
        }
        _setError('voice_submission_failed');
        return;
      }

      _state = VoiceInteractionState.speaking;
      _notify();
      await _synthesizer.speak(
        text: SpokenAnswerFormatter.format(response.answer, language),
        voiceIdentifier: voice.identifier,
      );
      if (_isCurrent(generation)) {
        _state = VoiceInteractionState.idle;
        _sessionGate.release(_sessionOwner);
        _notify();
        _finishCompletion();
      }
    } on VoiceAdapterException catch (error) {
      if (_isCurrent(generation)) _setError(error.code);
    } catch (_) {
      if (_isCurrent(generation)) _setError('voice_submission_failed');
    }
  }

  Future<void> stopSpeaking() async {
    if (_disposed || _state != VoiceInteractionState.speaking) return;
    ++_generation;
    await _synthesizer.stop();
    _state = VoiceInteractionState.idle;
    _errorCode = null;
    _sessionGate.release(_sessionOwner);
    _notify();
    _finishCompletion();
  }

  Future<void> cancel({String? owner}) async {
    if (_disposed || (owner != null && owner != _activeOwner)) return;
    final current = _cancelling;
    if (current != null) return current;
    final operation = _cancel();
    _cancelling = operation;
    try {
      await operation;
    } finally {
      if (identical(_cancelling, operation)) _cancelling = null;
    }
  }

  Future<void> _cancel({
    bool releaseSession = true,
    bool forceStopAdapters = false,
  }) async {
    ++_generation;
    if (forceStopAdapters || _sessionGate.isOwnedBy(_sessionOwner)) {
      await _synthesizer.stop();
      await _recognizer.cancel();
    }
    _state = VoiceInteractionState.idle;
    _activeOwner = null;
    _errorCode = null;
    _finalHandled = false;
    if (releaseSession) _sessionGate.release(_sessionOwner);
    _notify();
    _finishCompletion();
  }

  Future<void> _cancelForPreemption() =>
      _cancel(releaseSession: false, forceStopAdapters: true);

  RecognitionLocale? _selectLocale(
    List<RecognitionLocale> locales,
    String language,
  ) {
    final matches = locales
        .where((locale) => _languageCode(locale.id) == language)
        .toList(growable: false);
    if (matches.isEmpty) return null;
    return _preferRegion<RecognitionLocale>(
      matches,
      language,
      (locale) => locale.id,
    );
  }

  SpeechVoice? _selectVoice(List<SpeechVoice> voices, String language) {
    return selectSynthesisVoice(voices, language);
  }

  T _preferRegion<T>(
    List<T> values,
    String language,
    String Function(T value) localeOf,
  ) {
    final preferred = switch (language) {
      'fr' => const ['fr-fr', 'fr-ca'],
      'ar' => const ['ar-lb', 'ar-sa', 'ar-ae'],
      _ => const ['en-us', 'en-gb'],
    };
    for (final locale in preferred) {
      for (final value in values) {
        if (_normalizeLocale(localeOf(value)) == locale) return value;
      }
    }
    return values.first;
  }

  String _languageCode(String locale) =>
      _normalizeLocale(locale).split('-').first;

  String _normalizeLocale(String locale) =>
      locale.replaceAll('_', '-').toLowerCase();

  void _setError(String code) {
    final wasListening = _state == VoiceInteractionState.listening;
    _state = VoiceInteractionState.error;
    _errorCode = code;
    _sessionGate.release(_sessionOwner);
    if (wasListening) unawaited(_recognizer.cancel());
    unawaited(_playCue(SystemSoundType.tick));
    _notify();
    _finishCompletion();
  }

  void _finishCompletion() {
    final completion = _completion;
    _completion = null;
    if (completion != null && !completion.isCompleted) completion.complete();
  }

  Future<void> _playCue(SystemSoundType type) async {
    try {
      await SystemSound.play(type);
    } catch (_) {}
  }

  bool _isCurrent(int generation) => !_disposed && generation == _generation;

  void _ensureCurrent(int generation) {
    if (!_isCurrent(generation)) throw const _VoiceOperationCancelled();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      unawaited(cancel());
    }
  }

  Future<void> shutdown() async {
    if (_disposed) return;
    WidgetsBinding.instance.removeObserver(this);
    ++_generation;
    final cancelling = _cancelling;
    if (cancelling != null) await cancelling;
    await _synthesizer.dispose();
    await _recognizer.dispose();
    _sessionGate.release(_sessionOwner);
    _finishCompletion();
    _disposed = true;
    super.dispose();
  }
}

class _VoiceOperationCancelled implements Exception {
  const _VoiceOperationCancelled();
}
