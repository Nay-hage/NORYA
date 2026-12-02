import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/proactive_observation_speaker.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';
import 'package:multimedia_ai/core/voice/voice_session_gate.dart';
import 'package:multimedia_ai/features/live_camera/domain/proactive_observation.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final now = DateTime.utc(2026, 11, 28, 10);

  test('formats deterministic English, French, and Arabic speech', () {
    final event = _event(now);

    expect(
      ProactiveObservationSpeechFormatter.format(event, 'en'),
      'A person is visible near the center of the camera view.',
    );
    expect(
      ProactiveObservationSpeechFormatter.format(event, 'fr'),
      "Une personne est visible au centre de l'image de la caméra.",
    );
    expect(
      ProactiveObservationSpeechFormatter.format(event, 'ar'),
      'يظهر شخص في وسط مجال الكاميرا.',
    );
  });

  test('prefers a Lebanese Arabic synthesis voice', () async {
    final synthesizer = _Synthesizer()
      ..availableVoices = const [
        SpeechVoice(
          identifier: 'standard-ar-lb',
          name: 'Standard Lebanese Arabic',
          language: 'ar-LB',
        ),
        SpeechVoice(
          identifier: 'enhanced-ar-ae',
          name: 'Enhanced Emirati Arabic',
          language: 'ar-AE',
          quality: SpeechVoiceQuality.enhanced,
        ),
      ];
    final speaker = ProactiveObservationSpeaker(
      sessionGate: VoiceSessionGate(),
      synthesizer: synthesizer,
      languageProvider: () => 'ar',
      userInteractionBusy: () => false,
      pausePassiveWakeListener: () async => false,
      clock: () => now,
    );

    await speaker.handle(_event(now));

    expect(synthesizer.voiceIdentifiers, ['standard-ar-lb']);
    await speaker.shutdown();
  });

  test('discards expired events and events during user interaction', () async {
    var busy = true;
    final synthesizer = _Synthesizer();
    final speaker = ProactiveObservationSpeaker(
      sessionGate: VoiceSessionGate(),
      synthesizer: synthesizer,
      languageProvider: () => 'en',
      userInteractionBusy: () => busy,
      pausePassiveWakeListener: () async => false,
      clock: () => now,
    );

    await speaker.handle(_event(now));
    busy = false;
    await speaker.handle(
      _event(now).copyWith(expiresAt: now.subtract(const Duration(seconds: 1))),
    );

    expect(synthesizer.spoken, isEmpty);
    await speaker.shutdown();
  });

  test('user question preempts proactive speech and stops playback', () async {
    final gate = VoiceSessionGate();
    final synthesizer = _Synthesizer()..holdPlayback = true;
    final speaker = ProactiveObservationSpeaker(
      sessionGate: gate,
      synthesizer: synthesizer,
      languageProvider: () => 'en',
      userInteractionBusy: () => false,
      pausePassiveWakeListener: () async => false,
      clock: () => now,
    );

    final speaking = speaker.handle(_event(now));
    await _waitFor(() => speaker.speaking);
    final userOwner = Object();
    expect(
      await gate.acquire(
        userOwner,
        preemptExisting: true,
        onPreempt: () async {},
      ),
      isTrue,
    );
    await speaking;

    expect(synthesizer.stopCount, 1);
    expect(gate.isOwnedBy(userOwner), isTrue);
    gate.release(userOwner);
    await speaker.shutdown();
  });

  test(
    'temporarily pauses the passive wake listener before speaking',
    () async {
      final gate = VoiceSessionGate();
      final passiveOwner = Object();
      await gate.acquire(passiveOwner, onPreempt: () async {});
      var pauseCalls = 0;
      final synthesizer = _Synthesizer();
      final speaker = ProactiveObservationSpeaker(
        sessionGate: gate,
        synthesizer: synthesizer,
        languageProvider: () => 'ar',
        userInteractionBusy: () => false,
        pausePassiveWakeListener: () async {
          pauseCalls++;
          gate.release(passiveOwner);
          return true;
        },
        clock: () => now,
      );

      await speaker.handle(_event(now));

      expect(pauseCalls, 1);
      expect(synthesizer.spoken, ['يظهر شخص في وسط مجال الكاميرا.']);
      expect(synthesizer.voiceIdentifiers, ['ar']);
      await speaker.shutdown();
    },
  );

  test('discards observations while the application is backgrounded', () async {
    final synthesizer = _Synthesizer();
    final speaker = ProactiveObservationSpeaker(
      sessionGate: VoiceSessionGate(),
      synthesizer: synthesizer,
      languageProvider: () => 'en',
      userInteractionBusy: () => false,
      pausePassiveWakeListener: () async => false,
      clock: () => now,
    );

    speaker.didChangeAppLifecycleState(AppLifecycleState.paused);
    await speaker.handle(_event(now));
    expect(synthesizer.spoken, isEmpty);

    speaker.didChangeAppLifecycleState(AppLifecycleState.resumed);
    await speaker.handle(_event(now));
    expect(synthesizer.spoken, hasLength(1));
    await speaker.shutdown();
  });
}

ProactiveObservationEvent _event(DateTime now) => ProactiveObservationEvent(
  sequence: 1,
  category: ProactiveObservationCategory.person,
  position: ProactiveObservationPosition.center,
  observedAt: now.subtract(const Duration(seconds: 1)),
  expiresAt: now.add(const Duration(seconds: 2)),
);

extension on ProactiveObservationEvent {
  ProactiveObservationEvent copyWith({DateTime? expiresAt}) =>
      ProactiveObservationEvent(
        sequence: sequence,
        category: category,
        position: position,
        observedAt: observedAt,
        expiresAt: expiresAt ?? this.expiresAt,
      );
}

Future<void> _waitFor(bool Function() condition) async {
  for (var i = 0; i < 20 && !condition(); i++) {
    await Future<void>.delayed(Duration.zero);
  }
  expect(condition(), isTrue);
}

class _Synthesizer implements SpeechSynthesizerAdapter {
  final spoken = <String>[];
  final voiceIdentifiers = <String>[];
  List<SpeechVoice> availableVoices = const [
    SpeechVoice(identifier: 'en', name: 'English', language: 'en-US'),
    SpeechVoice(identifier: 'fr', name: 'French', language: 'fr-FR'),
    SpeechVoice(identifier: 'ar', name: 'Arabic', language: 'ar-LB'),
  ];
  bool holdPlayback = false;
  int stopCount = 0;
  Completer<String>? playback;

  @override
  Future<void> dispose() async {}

  @override
  Future<String> speak({
    required String text,
    required String voiceIdentifier,
  }) async {
    spoken.add(text);
    voiceIdentifiers.add(voiceIdentifier);
    if (!holdPlayback) return 'completed';
    playback = Completer<String>();
    return playback!.future;
  }

  @override
  Future<void> stop() async {
    stopCount++;
    if (playback != null && !playback!.isCompleted) {
      playback!.complete('cancelled');
    }
  }

  @override
  Future<List<SpeechVoice>> voices() async => availableVoices;
}
