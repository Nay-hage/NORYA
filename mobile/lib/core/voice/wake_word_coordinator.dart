import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'voice_adapters.dart';
import 'voice_command_recognizer.dart';
import 'voice_session_gate.dart';
import 'wake_phrase_matcher.dart';

enum WakeWordState {
  disabled,
  standby,
  listening,
  acknowledging,
  conversation,
  error,
}

class HandsFreeQuestionHandler {
  const HandsFreeQuestionHandler({required this.start, required this.cancel});

  final Future<void> Function(String? initialUtterance) start;
  final Future<void> Function() cancel;
}

abstract final class HandsFreeQuestionTargets {
  static const historical = 'historicalAsk';
  static const liveCamera = 'liveCameraAsk';
  static const assistantMemory = 'handsFreeAssistantMemory';
  static const assistantLive = 'handsFreeAssistantLive';
}

class WakeWordCoordinator extends ChangeNotifier with WidgetsBindingObserver {
  WakeWordCoordinator({
    required this.sessionGate,
    required this.language,
    SpeechRecognizerAdapter? recognizer,
    SpeechSynthesizerAdapter? synthesizer,
    WakePhraseMatcher? matcher,
    VoiceCommandRecognizer? commandRecognizer,
    Future<void> Function()? confirmationCue,
    this.disposeAdapters = true,
    this.restartDelay = const Duration(seconds: 1),
  }) : _recognizer = recognizer ?? AppleSpeechRecognizerAdapter(),
       _synthesizer = synthesizer ?? AppleSpeechSynthesizerAdapter(),
       _matcher = matcher ?? WakePhraseMatcher(),
       _commandRecognizer = commandRecognizer ?? VoiceCommandRecognizer(),
       _confirmationCue = confirmationCue ?? _defaultConfirmationCue {
    sessionGate.addListener(_handleGateChanged);
    WidgetsBinding.instance.addObserver(this);
  }

  static const _acknowledgments = {
    'en': "I'm listening.",
    'fr': "Je t'écoute.",
    'ar': 'أهلا، عم بسمعك.',
  };

  final VoiceSessionGate sessionGate;
  final SpeechRecognizerAdapter _recognizer;
  final SpeechSynthesizerAdapter _synthesizer;
  final WakePhraseMatcher _matcher;
  final VoiceCommandRecognizer _commandRecognizer;
  final Future<void> Function() _confirmationCue;
  final bool disposeAdapters;
  final Duration restartDelay;
  final Object _sessionOwner = Object();

  WakeWordState _state = WakeWordState.disabled;
  String language;
  String? _recognizedPhrase;
  String? _errorCode;
  Timer? _restartTimer;
  int _generation = 0;
  bool _enabled = false;
  bool _foreground = true;
  bool _wakeHandled = false;
  _PartialWakeCommand? _latestPartialCommand;
  bool _disposed = false;
  final Map<String, HandsFreeQuestionHandler> _questionHandlers = {};
  String? _activeQuestionTarget;
  HandsFreeQuestionHandler? _activeConversation;

  WakeWordState get state => _state;
  bool get enabled => _enabled;
  bool get microphoneActive => _state == WakeWordState.listening;
  String? get recognizedPhrase => _recognizedPhrase;
  String? get errorCode => _errorCode;

  void registerQuestionHandler(
    String target,
    HandsFreeQuestionHandler handler,
  ) {
    _questionHandlers[target] = handler;
  }

  void unregisterQuestionHandler(String target) {
    _questionHandlers.remove(target);
  }

  void setActiveQuestionTarget(String? target) {
    _activeQuestionTarget = target;
  }

  Future<bool> pauseForProactiveSpeech() async {
    if (_disposed ||
        !_enabled ||
        !_foreground ||
        _state != WakeWordState.listening ||
        _wakeHandled) {
      return false;
    }
    await _stopCurrentSession(WakeWordState.standby, forceStopAdapters: true);
    return !_disposed && _enabled && _foreground;
  }

  Future<void> setEnabled(bool value) async {
    if (_disposed || value == _enabled) return;
    _enabled = value;
    _errorCode = null;
    _recognizedPhrase = null;

    if (!value) {
      await _cancelActiveConversation();
      await _stopCurrentSession(WakeWordState.disabled);
      return;
    }

    _state = WakeWordState.standby;
    _notify();
    _scheduleRestart(Duration.zero);
  }

  Future<void> updateLanguage(String language) async {
    if (_disposed || language == this.language) return;
    this.language = language;
    _recognizedPhrase = null;
    _errorCode = null;
    if (!_enabled) {
      _notify();
      return;
    }
    await _cancelActiveConversation();
    await _stopCurrentSession(WakeWordState.standby);
    _scheduleRestart(restartDelay);
  }

  void _handleGateChanged() {
    if (_disposed || !_enabled || !_foreground) return;
    if (_state == WakeWordState.standby && sessionGate.isAvailable) {
      _scheduleRestart(restartDelay);
    }
  }

  void _scheduleRestart(Duration delay) {
    if (_disposed || !_enabled || !_foreground) return;
    _restartTimer?.cancel();
    _restartTimer = Timer(delay, () => unawaited(_startListeningCycle()));
  }

  Future<void> _startListeningCycle() async {
    _restartTimer = null;
    if (_disposed || !_enabled || !_foreground) return;
    if (_state != WakeWordState.standby) return;

    final acquired = await sessionGate.acquire(
      _sessionOwner,
      onPreempt: _pauseForOtherVoiceInteraction,
    );
    if (!acquired) return;

    final generation = ++_generation;
    _wakeHandled = false;
    _latestPartialCommand = null;
    _errorCode = null;

    try {
      await _recognizer.initialize();
      _ensureCurrent(generation);
      final locale = _selectLocale(await _recognizer.locales());
      _ensureCurrent(generation);
      if (locale == null) {
        throw const VoiceAdapterException('speech_language_unavailable');
      }

      _state = WakeWordState.listening;
      _notify();
      await _recognizer.listen(
        localeId: locale.id,
        onResult: (result) {
          if (!_isCurrent(generation) || _wakeHandled) return;
          final phrase = result.text.trim();
          final match = _matcher.match(phrase, language);
          if (!result.isFinal) {
            _updatePartialCommand(match);
            return;
          }
          final resolved = _resolveFinalMatch(match);
          _latestPartialCommand = null;
          if (resolved != null) {
            _wakeHandled = true;
            unawaited(_acknowledge(generation, phrase, resolved));
          }
        },
        onStatus: (status) {
          if (!_isCurrent(generation) || _wakeHandled) return;
          if (status == 'done') unawaited(_completeCycle(generation));
        },
        onError: (code) {
          if (!_isCurrent(generation) || _wakeHandled) return;
          _setError(code);
        },
      );
    } on VoiceAdapterException catch (error) {
      if (_isCurrent(generation)) _setError(error.code);
    } catch (_) {
      if (_isCurrent(generation)) _setError('speech_recognition_failed');
    }
  }

  void _updatePartialCommand(WakePhraseMatch? match) {
    if (match == null || match.remainder.isEmpty) {
      _latestPartialCommand = null;
      return;
    }
    final command = _commandRecognizer.match(match.remainder, language);
    if (command == null) {
      _latestPartialCommand = null;
      return;
    }
    _latestPartialCommand = _PartialWakeCommand(
      wakePhrase: match.wakePhrase,
      remainder: match.remainder,
    );
  }

  WakePhraseMatch? _resolveFinalMatch(WakePhraseMatch? match) {
    if (match == null || match.remainder.isNotEmpty) return match;
    final partial = _latestPartialCommand;
    if (partial == null || partial.wakePhrase != match.wakePhrase) return match;
    return WakePhraseMatch(
      wakePhrase: match.wakePhrase,
      remainder: partial.remainder,
    );
  }

  Future<void> _acknowledge(
    int generation,
    String phrase,
    WakePhraseMatch match,
  ) async {
    _state = WakeWordState.acknowledging;
    _recognizedPhrase = phrase;
    _notify();

    try {
      await _recognizer.stop();
      _ensureCurrent(generation);
      await _confirmationCue();
      _ensureCurrent(generation);
      final voice = _selectVoice(await _synthesizer.voices());
      _ensureCurrent(generation);
      if (voice == null) {
        throw const VoiceAdapterException('speech_voice_unavailable');
      }
      await _synthesizer.speak(
        text: _acknowledgments[language] ?? _acknowledgments['en']!,
        voiceIdentifier: voice.identifier,
      );
      _ensureCurrent(generation);
      final handler = _activeQuestionTarget == null
          ? null
          : _questionHandlers[_activeQuestionTarget];
      if (handler != null) {
        _activeConversation = handler;
        _state = WakeWordState.conversation;
        _notify();
        sessionGate.release(_sessionOwner);
        await handler.start(match.remainder.isEmpty ? null : match.remainder);
        _activeConversation = null;
        _ensureCurrent(generation);
      }
      sessionGate.release(_sessionOwner);
      _state = WakeWordState.standby;
      _notify();
      _scheduleRestart(restartDelay);
    } on VoiceAdapterException catch (error) {
      if (_isCurrent(generation)) _setError(error.code);
    } on _WakeOperationCancelled {
      return;
    } catch (_) {
      if (_isCurrent(generation)) _setError('speech_playback_failed');
    }
  }

  Future<void> _completeCycle(int generation) async {
    if (!_isCurrent(generation) || _wakeHandled) return;
    ++_generation;
    _latestPartialCommand = null;
    try {
      await _recognizer.cancel();
    } catch (_) {}
    sessionGate.release(_sessionOwner);
    if (!_enabled || !_foreground || _disposed) return;
    _state = WakeWordState.standby;
    _notify();
    _scheduleRestart(restartDelay);
  }

  Future<void> _pauseForOtherVoiceInteraction() async {
    await _stopCurrentSession(WakeWordState.standby, forceStopAdapters: true);
  }

  Future<void> _stopCurrentSession(
    WakeWordState nextState, {
    bool forceStopAdapters = false,
  }) async {
    ++_generation;
    _restartTimer?.cancel();
    _restartTimer = null;
    _latestPartialCommand = null;
    if (forceStopAdapters || sessionGate.isOwnedBy(_sessionOwner)) {
      try {
        await _recognizer.cancel();
      } catch (_) {}
      try {
        await _synthesizer.stop();
      } catch (_) {}
    }
    sessionGate.release(_sessionOwner);
    if (_disposed) return;
    _state = nextState;
    _wakeHandled = false;
    _notify();
  }

  Future<void> _cancelActiveConversation() async {
    final conversation = _activeConversation;
    _activeConversation = null;
    if (conversation == null) return;
    try {
      await conversation.cancel();
    } catch (_) {}
  }

  Future<void> _pauseForLifecycle() async {
    await _cancelActiveConversation();
    await _stopCurrentSession(WakeWordState.standby);
  }

  RecognitionLocale? _selectLocale(List<RecognitionLocale> locales) {
    final matches = locales
        .where((locale) => _languageCode(locale.id) == language)
        .toList(growable: false);
    if (matches.isEmpty) return null;
    return _preferRegion<RecognitionLocale>(matches, (locale) => locale.id);
  }

  SpeechVoice? _selectVoice(List<SpeechVoice> voices) {
    return selectSynthesisVoice(voices, language);
  }

  T _preferRegion<T>(List<T> values, String Function(T value) localeOf) {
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
    _generation++;
    _restartTimer?.cancel();
    _restartTimer = null;
    _errorCode = code;
    _state = WakeWordState.error;
    _latestPartialCommand = null;
    sessionGate.release(_sessionOwner);
    unawaited(_recognizer.cancel());
    _notify();
  }

  bool _isCurrent(int generation) =>
      !_disposed && generation == _generation && _enabled && _foreground;

  void _ensureCurrent(int generation) {
    if (!_isCurrent(generation)) throw const _WakeOperationCancelled();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  static Future<void> _defaultConfirmationCue() async {
    try {
      await SystemSound.play(SystemSoundType.click);
    } catch (_) {}
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _foreground = true;
      if (_enabled && _state != WakeWordState.error) {
        _state = WakeWordState.standby;
        _notify();
        _scheduleRestart(restartDelay);
      }
      return;
    }

    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _foreground = false;
      if (_enabled) unawaited(_pauseForLifecycle());
    }
  }

  Future<void> shutdown() async {
    if (_disposed) return;
    WidgetsBinding.instance.removeObserver(this);
    sessionGate.removeListener(_handleGateChanged);
    _enabled = false;
    await _cancelActiveConversation();
    await _stopCurrentSession(WakeWordState.disabled);
    if (disposeAdapters) {
      await _recognizer.dispose();
      await _synthesizer.dispose();
    }
    _disposed = true;
    super.dispose();
  }
}

class _PartialWakeCommand {
  const _PartialWakeCommand({
    required this.wakePhrase,
    required this.remainder,
  });

  final String wakePhrase;
  final String remainder;
}

class _WakeOperationCancelled implements Exception {
  const _WakeOperationCancelled();
}
