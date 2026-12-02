import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/api/fast_api_client.dart';
import 'package:multimedia_ai/features/live_camera/data/live_session.dart';
import 'package:multimedia_ai/features/live_camera/data/proactive_observation_api.dart';
import 'package:multimedia_ai/features/live_camera/data/proactive_observation_service.dart';
import 'package:multimedia_ai/features/live_camera/domain/proactive_observation.dart';

void main() {
  const session = LiveSession(id: 'session-a', accessToken: 'secret');
  final now = DateTime.utc(2026, 11, 28, 10);

  test(
    'configures one session and rejects duplicate and expired events',
    () async {
      final api = _FakeObservationApi([
        _poll(event: _event(1, now: now), sequence: 1),
        _poll(event: _event(1, now: now), sequence: 1),
        _poll(
          event: _event(2, now: now.subtract(const Duration(seconds: 10))),
          sequence: 2,
        ),
        _poll(event: _event(3, now: now), sequence: 3),
      ]);
      final received = <int>[];
      final completed = Completer<void>();
      final service = ProactiveObservationService(
        api: api,
        session: session,
        clock: () => now,
        onObservation: (event) async {
          received.add(event.sequence);
          if (event.sequence == 3 && !completed.isCompleted) {
            completed.complete();
          }
        },
        onError: fail,
      );

      await service.start();
      await completed.future.timeout(const Duration(seconds: 1));
      await service.stop();

      expect(received, [1, 3]);
      expect(api.configureCalls, [true, false]);
      expect(api.polledSessions, everyElement('session-a'));
      expect(api.afterSequences.take(4), [0, 1, 1, 2]);
    },
  );

  test('uses bounded retry and reports a network failure', () async {
    final api = _FakeObservationApi([
      const ApiException('connection_failed'),
      const ApiException('timeout'),
    ]);
    final delays = <Duration>[];
    final error = Completer<String>();
    final service = ProactiveObservationService(
      api: api,
      session: session,
      maxConsecutiveFailures: 2,
      delay: (duration) async => delays.add(duration),
      onObservation: (_) async {},
      onError: error.complete,
    );

    await service.start();
    expect(await error.future.timeout(const Duration(seconds: 1)), 'timeout');
    expect(service.active, isFalse);
    expect(delays, [const Duration(seconds: 1)]);
  });

  test('stop cancels delivery from an old session response', () async {
    final pending = Completer<ProactiveObservationPollResult>();
    final api = _FakeObservationApi([pending]);
    final received = <ProactiveObservationEvent>[];
    final service = ProactiveObservationService(
      api: api,
      session: session,
      clock: () => now,
      onObservation: (event) async => received.add(event),
      onError: fail,
    );

    await service.start();
    await service.stop(notifyBackend: false);
    pending.complete(_poll(event: _event(1, now: now), sequence: 1));
    await Future<void>.delayed(Duration.zero);

    expect(received, isEmpty);
    expect(service.active, isFalse);
  });
}

ProactiveObservationEvent _event(int sequence, {required DateTime now}) =>
    ProactiveObservationEvent(
      sequence: sequence,
      category: ProactiveObservationCategory.person,
      position: ProactiveObservationPosition.center,
      observedAt: now.subtract(const Duration(seconds: 1)),
      expiresAt: now.add(const Duration(seconds: 2)),
    );

ProactiveObservationPollResult _poll({
  required ProactiveObservationEvent event,
  required int sequence,
}) => ProactiveObservationPollResult(
  enabled: true,
  sequence: sequence,
  event: event,
);

class _FakeObservationApi implements ProactiveObservationApi {
  _FakeObservationApi(this.results);

  final List<Object> results;
  final configureCalls = <bool>[];
  final polledSessions = <String>[];
  final afterSequences = <int>[];

  @override
  Future<ProactiveObservationState> configureProactiveObservations({
    required LiveSession session,
    required bool enabled,
  }) async {
    configureCalls.add(enabled);
    return ProactiveObservationState(enabled: enabled, sequence: 0);
  }

  @override
  Future<ProactiveObservationPollResult> pollProactiveObservations({
    required LiveSession session,
    required int afterSequence,
    required int waitSeconds,
  }) async {
    polledSessions.add(session.id);
    afterSequences.add(afterSequence);
    if (results.isEmpty) {
      return Completer<ProactiveObservationPollResult>().future;
    }
    final result = results.removeAt(0);
    if (result is ApiException) throw result;
    if (result is Completer<ProactiveObservationPollResult>) {
      return result.future;
    }
    return result as ProactiveObservationPollResult;
  }
}
