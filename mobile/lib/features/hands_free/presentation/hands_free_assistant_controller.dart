import 'dart:async';

import 'package:flutter/widgets.dart';

import '../../../app/app_controller.dart';
import '../../../core/api/fast_api_client.dart';
import '../../../core/voice/voice_command_recognizer.dart';
import '../../../core/voice/voice_interaction_coordinator.dart';
import '../../../core/voice/wake_word_coordinator.dart';
import '../../ask_ai/data/historical_ask_service.dart';
import '../../live_camera/presentation/live_camera_view_model.dart';

enum HandsFreeAssistantMode { memory, live }

class HandsFreeAssistantController extends ChangeNotifier
    with WidgetsBindingObserver {
  HandsFreeAssistantController({
    required this.appController,
    required this.wakeWordCoordinator,
    required this.voiceCoordinator,
    required this.cameraController,
    required this.historicalAskService,
    VoiceCommandRecognizer? commandRecognizer,
  }) : _commandRecognizer = commandRecognizer ?? VoiceCommandRecognizer(),
       _languageCode = appController.locale.languageCode,
       _automaticListeningEnabled =
           appController.automaticHandsFreeListeningEnabled {
    appController.addListener(_handleAppControllerChanged);
    wakeWordCoordinator.addListener(_handleWakeChanged);
    voiceCoordinator.addListener(_forwardChanges);
    cameraController.addListener(_handleCameraChanged);
    wakeWordCoordinator.registerQuestionHandler(
      HandsFreeQuestionTargets.assistantMemory,
      HandsFreeQuestionHandler(
        start: _startMemoryQuestion,
        cancel: _cancelVoiceQuestion,
      ),
    );
    wakeWordCoordinator.registerQuestionHandler(
      HandsFreeQuestionTargets.assistantLive,
      HandsFreeQuestionHandler(
        start: _startLiveQuestion,
        cancel: _cancelVoiceQuestion,
      ),
    );
    WidgetsBinding.instance.addObserver(this);
  }

  static const voiceOwner = 'handsFreeAssistant';

  final AppController appController;
  final WakeWordCoordinator wakeWordCoordinator;
  final VoiceInteractionCoordinator voiceCoordinator;
  final LiveCameraController cameraController;
  final HistoricalAskService historicalAskService;
  final VoiceCommandRecognizer _commandRecognizer;

  HandsFreeAssistantMode _mode = HandsFreeAssistantMode.memory;
  bool _running = false;
  bool _transitioning = false;
  bool _loading = false;
  String _question = '';
  String? _answer;
  bool _uncertain = false;
  String? _errorCode;
  late String _languageCode;
  bool _disposed = false;
  bool _stopping = false;
  bool _screenActive = false;
  bool _stopAfterConversation = false;
  bool _automaticListeningEnabled;
  Future<void>? _backgroundStop;
  int _requestGeneration = 0;

  HandsFreeAssistantMode get mode => _mode;
  bool get running => _running;
  bool get transitioning => _transitioning;
  bool get loading => _loading;
  String get question => _question;
  String? get answer => _answer;
  bool get uncertain => _uncertain;
  String? get errorCode =>
      _errorCode ??
      (wakeWordCoordinator.state == WakeWordState.error
          ? wakeWordCoordinator.errorCode
          : null) ??
      (voiceCoordinator.isActiveFor(voiceOwner) &&
              voiceCoordinator.state == VoiceInteractionState.error
          ? voiceCoordinator.errorCode
          : null);
  String get languageCode => _languageCode;
  bool get screenActive => _screenActive;

  Future<void> setScreenActive(bool active) async {
    if (_disposed || active == _screenActive) return;
    _screenActive = active;
    if (!active) {
      await stop();
      // A quick navigation away and back can change the desired state while
      // cleanup is still running. Honor the latest state after cleanup rather
      // than leaving automatic listening silently stopped.
      if (!_disposed && _screenActive && _automaticListeningEnabled) {
        await start();
      }
      return;
    }
    if (_automaticListeningEnabled) await start();
  }

  Future<void> start() async {
    if (_disposed || _running || _transitioning) return;
    _transitioning = true;
    _errorCode = null;
    _question = '';
    _answer = null;
    _uncertain = false;
    _notify();

    try {
      if (!appController.hasBackendAddress) {
        _errorCode = 'invalid_backend_url';
        return;
      }
      if (_mode == HandsFreeAssistantMode.live) {
        await cameraController.start();
        final ready = await _waitForCamera();
        if (!ready) {
          _errorCode = cameraController.errorCode ?? 'webrtc_failed';
          return;
        }
      }

      _setWakeTarget();
      await wakeWordCoordinator.setEnabled(true);
      if (_disposed) return;
      _running = wakeWordCoordinator.enabled;
    } finally {
      if (!_disposed) {
        _transitioning = false;
        _notify();
      }
    }
  }

  Future<void> stop() async {
    if (_disposed || _stopping) return;
    _stopping = true;
    _transitioning = true;
    _requestGeneration++;
    _notify();
    try {
      await wakeWordCoordinator.setEnabled(false);
      await _cancelVoiceQuestion();
      if (_mode == HandsFreeAssistantMode.live || cameraController.canStop) {
        await cameraController.stop();
      }
      _running = false;
      _loading = false;
    } finally {
      _stopping = false;
      if (!_disposed) {
        _transitioning = false;
        _notify();
      }
    }
  }

  Future<void> setMode(HandsFreeAssistantMode mode) async {
    if (_disposed || mode == _mode) return;
    await stop();
    _mode = mode;
    _errorCode = null;
    _question = '';
    _answer = null;
    _uncertain = false;
    _setWakeTarget();
    _notify();
  }

  void activateTarget() {
    if (_disposed) return;
    _setWakeTarget();
  }

  Future<void> _startMemoryQuestion(String? initialUtterance) async {
    await voiceCoordinator.startQuestionAndWait(
      owner: voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: _routeVoiceInput,
      submissionErrorCode: () => _errorCode,
      initialQuestion: initialUtterance,
    );
    await _applyDeferredStop();
  }

  Future<void> _startLiveQuestion(String? initialUtterance) async {
    if (!_running || !cameraController.canAskQuestion) {
      _errorCode = cameraController.errorCode ?? 'live_session_ended';
      _notify();
      return;
    }
    await voiceCoordinator.startQuestionAndWait(
      owner: voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: _routeVoiceInput,
      submissionErrorCode: () => _errorCode,
      initialQuestion: initialUtterance,
    );
    await _applyDeferredStop();
  }

  Future<VoiceQuestionAnswer?> _routeVoiceInput(
    String utterance,
    String language,
  ) async {
    final command = _commandRecognizer.match(utterance, language);
    if (command != null) return _executeCommand(command.intent, language);
    return _mode == HandsFreeAssistantMode.live
        ? _submitLiveQuestion(utterance, language)
        : _submitMemoryQuestion(utterance, language);
  }

  Future<VoiceQuestionAnswer?> _executeCommand(
    VoiceCommandIntent intent,
    String language,
  ) async {
    if (_transitioning) {
      return VoiceQuestionAnswer(
        answer: _commandMessage('busy', language),
        language: language,
      );
    }
    _transitioning = true;
    _errorCode = null;
    _notify();
    try {
      switch (intent) {
        case VoiceCommandIntent.openLiveCamera:
        case VoiceCommandIntent.startCamera:
        case VoiceCommandIntent.switchToLiveMode:
          _mode = HandsFreeAssistantMode.live;
          _setWakeTarget();
          if (cameraController.state != LiveCameraState.streaming) {
            await cameraController.start();
            if (!await _waitForCamera()) {
              _errorCode = cameraController.errorCode ?? 'webrtc_failed';
              return VoiceQuestionAnswer(
                answer: _commandMessage('cameraFailed', language),
                language: language,
              );
            }
          }
          return VoiceQuestionAnswer(
            answer: _commandMessage('cameraStarted', language),
            language: language,
          );
        case VoiceCommandIntent.stopCamera:
          if (cameraController.canStop ||
              cameraController.state != LiveCameraState.idle) {
            await cameraController.stop();
          }
          _mode = HandsFreeAssistantMode.memory;
          _setWakeTarget();
          return VoiceQuestionAnswer(
            answer: _commandMessage('cameraStopped', language),
            language: language,
          );
        case VoiceCommandIntent.openMemory:
          if (cameraController.canStop ||
              cameraController.state != LiveCameraState.idle) {
            await cameraController.stop();
          }
          _mode = HandsFreeAssistantMode.memory;
          _setWakeTarget();
          return VoiceQuestionAnswer(
            answer: _commandMessage('memoryReady', language),
            language: language,
          );
        case VoiceCommandIntent.returnToAssistant:
          if (cameraController.canStop ||
              cameraController.state != LiveCameraState.idle) {
            await cameraController.stop();
          }
          _mode = HandsFreeAssistantMode.memory;
          _setWakeTarget();
          return VoiceQuestionAnswer(
            answer: _commandMessage('assistantReady', language),
            language: language,
          );
        case VoiceCommandIntent.stopListening:
          _stopAfterConversation = true;
          return VoiceQuestionAnswer(
            answer: _commandMessage('listeningStopped', language),
            language: language,
          );
      }
    } finally {
      _transitioning = false;
      _notify();
    }
  }

  Future<void> _applyDeferredStop() async {
    if (!_stopAfterConversation || _disposed) return;
    _stopAfterConversation = false;
    await stop();
  }

  String _commandMessage(String key, String language) {
    const messages = <String, Map<String, String>>{
      'cameraStarted': {
        'en': 'The live camera is ready.',
        'fr': 'La caméra en direct est prête.',
        'ar': 'فتحت الكاميرا.',
      },
      'cameraStopped': {
        'en': 'The camera is stopped. Memory mode is ready.',
        'fr': 'La caméra est arrêtée. Le mode mémoire est prêt.',
        'ar': 'سكّرت الكاميرا. الذاكرة جاهزة.',
      },
      'cameraFailed': {
        'en': 'I could not start the live camera. Review the displayed camera error.',
        'fr': "Je n'ai pas pu démarrer la caméra. Consultez l'erreur affichée.",
        'ar': 'ما قدرت افتح الكاميرا.',
      },
      'memoryReady': {
        'en': 'Memory mode is ready.',
        'fr': 'Le mode mémoire est prêt.',
        'ar': 'الذاكرة جاهزة.',
      },
      'assistantReady': {
        'en': 'The Hands-Free Assistant is ready.',
        'fr': "L'assistant mains libres est prêt.",
        'ar': 'المساعد الصوتي جاهز.',
      },
      'listeningStopped': {
        'en': 'Hands-Free listening is now off.',
        'fr': "L'écoute mains libres est maintenant désactivée.",
        'ar': 'وقّفت الاستماع.',
      },
      'busy': {
        'en': 'Please wait for the current camera action to finish.',
        'fr': "Attendez la fin de l'action de la caméra.",
        'ar': 'الرجاء الانتظار حتى تنتهي عملية الكاميرا الحالية.',
      },
    };
    return messages[key]?[language] ?? messages[key]?['en'] ?? '';
  }

  Future<VoiceQuestionAnswer?> _submitMemoryQuestion(
    String question,
    String language,
  ) async {
    final generation = ++_requestGeneration;
    _loading = true;
    _errorCode = null;
    _answer = null;
    _uncertain = false;
    _notify();
    try {
      final response = await historicalAskService.ask(question, language);
      if (_disposed || generation != _requestGeneration) return null;
      _answer = response.answer;
      _uncertain = response.uncertain;
      return VoiceQuestionAnswer(
        answer: response.answer,
        language: response.language,
      );
    } on ApiException catch (error) {
      if (!_disposed && generation == _requestGeneration) {
        _errorCode = error.code;
      }
      return null;
    } finally {
      if (!_disposed && generation == _requestGeneration) {
        _loading = false;
        _notify();
      }
    }
  }

  Future<VoiceQuestionAnswer?> _submitLiveQuestion(
    String question,
    String language,
  ) async {
    final generation = ++_requestGeneration;
    _loading = true;
    _errorCode = null;
    _answer = null;
    _uncertain = false;
    _notify();
    try {
      await cameraController.askQuestion(question, language);
      if (_disposed || generation != _requestGeneration) return null;
      final response = cameraController.questionResponse;
      if (response == null) {
        _errorCode = cameraController.questionErrorCode ?? 'request_failed';
        return null;
      }
      _answer = response.answer;
      _uncertain = response.uncertain;
      return VoiceQuestionAnswer(
        answer: response.answer,
        language: response.language,
      );
    } catch (_) {
      if (!_disposed && generation == _requestGeneration) {
        _errorCode = 'request_failed';
      }
      return null;
    } finally {
      if (!_disposed && generation == _requestGeneration) {
        _loading = false;
        _notify();
      }
    }
  }

  void _updateTranscript(String transcript) {
    _question = transcript;
    _notify();
  }

  Future<void> _cancelVoiceQuestion() =>
      voiceCoordinator.cancel(owner: voiceOwner);

  void _setWakeTarget() {
    wakeWordCoordinator.setActiveQuestionTarget(
      _mode == HandsFreeAssistantMode.memory
          ? HandsFreeQuestionTargets.assistantMemory
          : HandsFreeQuestionTargets.assistantLive,
    );
  }

  Future<bool> _waitForCamera() async {
    if (cameraController.state == LiveCameraState.streaming) return true;
    if (cameraController.state == LiveCameraState.error) return false;
    final completer = Completer<bool>();
    void listener() {
      if (cameraController.state == LiveCameraState.streaming &&
          !completer.isCompleted) {
        completer.complete(true);
      } else if (cameraController.state == LiveCameraState.error &&
          !completer.isCompleted) {
        completer.complete(false);
      }
    }

    cameraController.addListener(listener);
    try {
      return await completer.future.timeout(
        const Duration(seconds: 12),
        onTimeout: () => false,
      );
    } finally {
      cameraController.removeListener(listener);
    }
  }

  void _handleAppControllerChanged() {
    final language = appController.locale.languageCode;
    if (language != _languageCode) {
      _languageCode = language;
      _requestGeneration++;
      _question = '';
      _answer = null;
      _uncertain = false;
      _errorCode = null;
      _loading = false;
      _notify();
    }

    final automatic = appController.automaticHandsFreeListeningEnabled;
    if (automatic == _automaticListeningEnabled) return;
    _automaticListeningEnabled = automatic;
    if (!_screenActive) return;
    if (automatic) {
      unawaited(start());
    } else {
      unawaited(stop());
    }
  }

  void _handleCameraChanged() {
    if (_disposed) return;
    if (_running &&
        _mode == HandsFreeAssistantMode.live &&
        cameraController.state == LiveCameraState.error) {
      _errorCode = cameraController.errorCode ?? 'webrtc_failed';
      _running = false;
      unawaited(wakeWordCoordinator.setEnabled(false));
      unawaited(_cancelVoiceQuestion());
    }
    _notify();
  }

  void _handleWakeChanged() {
    if (_disposed) return;
    if (_running &&
        wakeWordCoordinator.state == WakeWordState.error &&
        !_stopping) {
      _errorCode = wakeWordCoordinator.errorCode ?? 'speech_recognition_failed';
      _running = false;
      unawaited(stop());
    }
    _notify();
  }

  void _forwardChanges() => _notify();

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(_resumeAutomaticListening());
      return;
    }
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _backgroundStop = stop();
    }
  }

  Future<void> _resumeAutomaticListening() async {
    final pendingStop = _backgroundStop;
    _backgroundStop = null;
    if (pendingStop != null) await pendingStop;
    if (_disposed || !_screenActive || !_automaticListeningEnabled) return;
    await start();
  }

  Future<void> shutdown() async {
    if (_disposed) return;
    WidgetsBinding.instance.removeObserver(this);
    await stop();
    appController.removeListener(_handleAppControllerChanged);
    wakeWordCoordinator.removeListener(_handleWakeChanged);
    voiceCoordinator.removeListener(_forwardChanges);
    cameraController.removeListener(_handleCameraChanged);
    wakeWordCoordinator.unregisterQuestionHandler(
      HandsFreeQuestionTargets.assistantMemory,
    );
    wakeWordCoordinator.unregisterQuestionHandler(
      HandsFreeQuestionTargets.assistantLive,
    );
    _disposed = true;
    super.dispose();
  }
}
