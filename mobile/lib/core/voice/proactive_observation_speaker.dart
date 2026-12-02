import 'dart:async';

import 'package:flutter/widgets.dart';

import '../../features/live_camera/domain/proactive_observation.dart';
import 'voice_adapters.dart';
import 'voice_session_gate.dart';

class ProactiveObservationSpeechFormatter {
  static String format(ProactiveObservationEvent event, String language) {
    final position = _position(event.position, language);
    return switch ((event.category, language)) {
      (ProactiveObservationCategory.person, 'fr') =>
        'Une personne est visible $position.',
      (ProactiveObservationCategory.chair, 'fr') =>
        'Une chaise est visible $position.',
      (ProactiveObservationCategory.vehicle, 'fr') =>
        'Un véhicule est visible $position.',
      (ProactiveObservationCategory.person, 'ar') => 'يظهر شخص $position.',
      (ProactiveObservationCategory.chair, 'ar') => 'يظهر كرسي $position.',
      (ProactiveObservationCategory.vehicle, 'ar') => 'تظهر مركبة $position.',
      (ProactiveObservationCategory.person, _) =>
        'A person is visible $position.',
      (ProactiveObservationCategory.chair, _) =>
        'A chair is visible $position.',
      (ProactiveObservationCategory.vehicle, _) =>
        'A vehicle is visible $position.',
    };
  }

  static String _position(
    ProactiveObservationPosition position,
    String language,
  ) {
    return switch ((position, language)) {
      (ProactiveObservationPosition.left, 'fr') =>
        "à gauche de l'image de la caméra",
      (ProactiveObservationPosition.center, 'fr') =>
        "au centre de l'image de la caméra",
      (ProactiveObservationPosition.right, 'fr') =>
        "à droite de l'image de la caméra",
      (ProactiveObservationPosition.left, 'ar') =>
        'في الجهة اليسرى من مجال الكاميرا',
      (ProactiveObservationPosition.center, 'ar') => 'في وسط مجال الكاميرا',
      (ProactiveObservationPosition.right, 'ar') =>
        'في الجهة اليمنى من مجال الكاميرا',
      (ProactiveObservationPosition.left, _) =>
        'near the left of the camera view',
      (ProactiveObservationPosition.center, _) =>
        'near the center of the camera view',
      (ProactiveObservationPosition.right, _) =>
        'near the right of the camera view',
    };
  }
}

class ProactiveObservationSpeaker with WidgetsBindingObserver {
  ProactiveObservationSpeaker({
    required this.sessionGate,
    required this.synthesizer,
    required this.languageProvider,
    required this.userInteractionBusy,
    required this.pausePassiveWakeListener,
    DateTime Function()? clock,
  }) : _clock = clock ?? DateTime.now {
    WidgetsBinding.instance.addObserver(this);
  }

  final VoiceSessionGate sessionGate;
  final SpeechSynthesizerAdapter synthesizer;
  final String Function() languageProvider;
  final bool Function() userInteractionBusy;
  final Future<bool> Function() pausePassiveWakeListener;
  final DateTime Function() _clock;
  final Object _owner = Object();

  bool _foreground = true;
  bool _speaking = false;
  bool _disposed = false;
  int _generation = 0;

  bool get speaking => _speaking;

  Future<void> handle(ProactiveObservationEvent event) async {
    if (_disposed || !_foreground || _speaking || userInteractionBusy()) return;
    if (event.isExpiredAt(_clock().toUtc())) return;

    if (!sessionGate.isAvailable) {
      final paused = await pausePassiveWakeListener();
      if (!paused) return;
    }
    if (_disposed || !_foreground || _speaking || userInteractionBusy()) return;
    if (event.isExpiredAt(_clock().toUtc())) return;

    final acquired = await sessionGate.acquire(
      _owner,
      onPreempt: _cancelForPreemption,
    );
    if (!acquired) return;
    final generation = ++_generation;
    try {
      final language = languageProvider();
      final voice = selectSynthesisVoice(await synthesizer.voices(), language);
      if (voice == null || !_isCurrent(generation)) return;
      if (userInteractionBusy() || event.isExpiredAt(_clock().toUtc())) return;
      _speaking = true;
      await synthesizer.speak(
        text: ProactiveObservationSpeechFormatter.format(event, language),
        voiceIdentifier: voice.identifier,
      );
    } catch (_) {
      // Proactive speech is best-effort and must not interrupt live assistance.
    } finally {
      if (_isCurrent(generation)) _speaking = false;
      sessionGate.release(_owner);
    }
  }

  Future<void> cancel() => _cancel(forceStop: false);

  Future<void> _cancelForPreemption() => _cancel(forceStop: true);

  Future<void> _cancel({required bool forceStop}) async {
    ++_generation;
    final wasSpeaking = _speaking;
    _speaking = false;
    if (forceStop || (wasSpeaking && sessionGate.isOwnedBy(_owner))) {
      await synthesizer.stop();
    }
    sessionGate.release(_owner);
  }

  bool _isCurrent(int generation) => !_disposed && generation == _generation;

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _foreground = true;
      return;
    }
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      _foreground = false;
      unawaited(cancel());
    }
  }

  Future<void> shutdown() async {
    if (_disposed) return;
    WidgetsBinding.instance.removeObserver(this);
    await cancel();
    _disposed = true;
  }
}
