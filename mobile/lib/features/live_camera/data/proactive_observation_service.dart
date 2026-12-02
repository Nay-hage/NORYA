import 'dart:async';
import 'dart:math' as math;

import '../../../core/api/fast_api_client.dart';
import '../domain/proactive_observation.dart';
import 'live_session.dart';
import 'proactive_observation_api.dart';

typedef ProactiveObservationHandler = Future<void> Function(
  ProactiveObservationEvent event,
);
typedef ObservationDelay = Future<void> Function(Duration duration);

class ProactiveObservationService {
  ProactiveObservationService({
    required this.api,
    required this.session,
    required this.onObservation,
    required this.onError,
    DateTime Function()? clock,
    ObservationDelay? delay,
    this.waitSeconds = 20,
    this.maxConsecutiveFailures = 3,
    this.maximumBackoff = const Duration(seconds: 4),
  }) : _clock = clock ?? DateTime.now,
       _delay = delay ?? Future<void>.delayed;

  final ProactiveObservationApi api;
  final LiveSession session;
  final ProactiveObservationHandler onObservation;
  final void Function(String code) onError;
  final DateTime Function() _clock;
  final ObservationDelay _delay;
  final int waitSeconds;
  final int maxConsecutiveFailures;
  final Duration maximumBackoff;

  int _generation = 0;
  int _lastSequence = 0;
  bool _active = false;
  Future<void>? _starting;

  bool get active => _active;
  int get lastSequence => _lastSequence;

  Future<void> start() {
    if (_active) return Future.value();
    final current = _starting;
    if (current != null) return current;
    final operation = _start();
    _starting = operation;
    return operation.whenComplete(() {
      if (identical(_starting, operation)) _starting = null;
    });
  }

  Future<void> _start() async {
    final generation = ++_generation;
    _lastSequence = 0;
    final state = await api.configureProactiveObservations(
      session: session,
      enabled: true,
    );
    if (generation != _generation) return;
    if (!state.enabled) {
      onError('proactive_observations_unavailable');
      return;
    }
    _active = true;
    _lastSequence = state.sequence;
    unawaited(_poll(generation));
  }

  Future<void> stop({bool notifyBackend = true}) async {
    ++_generation;
    _active = false;
    _lastSequence = 0;
    if (!notifyBackend) return;
    final starting = _starting;
    if (starting != null) {
      try {
        await starting;
      } catch (_) {
        // A final disable attempt below still makes stop safe to retry.
      }
    }
    try {
      await api.configureProactiveObservations(
        session: session,
        enabled: false,
      );
    } catch (_) {
      // Session termination still clears server-side state.
    }
  }

  Future<void> _poll(int generation) async {
    var failures = 0;
    while (_isCurrent(generation)) {
      try {
        final result = await api.pollProactiveObservations(
          session: session,
          afterSequence: _lastSequence,
          waitSeconds: waitSeconds,
        );
        if (!_isCurrent(generation)) return;
        failures = 0;
        if (!result.enabled) {
          _active = false;
          return;
        }

        final previousSequence = _lastSequence;
        final event = result.event;
        _lastSequence = math.max(_lastSequence, result.sequence);
        if (event == null || event.sequence <= previousSequence) continue;
        if (event.isExpiredAt(_clock().toUtc())) continue;
        await onObservation(event);
      } on ApiException catch (error) {
        if (!_isCurrent(generation)) return;
        if (error.code == 'session_ended') {
          _active = false;
          return;
        }
        failures++;
        if (failures >= maxConsecutiveFailures) {
          _active = false;
          onError(error.code);
          return;
        }
        await _delay(_backoff(failures));
      } catch (_) {
        if (!_isCurrent(generation)) return;
        failures++;
        if (failures >= maxConsecutiveFailures) {
          _active = false;
          onError('proactive_observations_unavailable');
          return;
        }
        await _delay(_backoff(failures));
      }
    }
  }

  Duration _backoff(int failures) {
    final seconds = math.min(1 << (failures - 1), maximumBackoff.inSeconds);
    return Duration(seconds: seconds);
  }

  bool _isCurrent(int generation) => _active && generation == _generation;
}
