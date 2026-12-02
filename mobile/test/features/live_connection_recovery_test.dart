import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/features/live_camera/domain/live_connection_recovery.dart';

void main() {
  test('temporary disconnection recovers and cancels timeout', () {
    final timers = <_ManualTimer>[];
    final coordinator = LiveConnectionRecoveryCoordinator(
      window: const Duration(seconds: 10),
      timerFactory: (duration, callback) {
        final timer = _ManualTimer(duration, callback);
        timers.add(timer);
        return timer;
      },
    );
    var timeouts = 0;

    expect(coordinator.begin(onTimeout: () => timeouts++), isTrue);
    expect(coordinator.active, isTrue);
    expect(coordinator.recovered(), isTrue);
    timers.single.fire();

    expect(coordinator.active, isFalse);
    expect(timeouts, 0);
  });

  test('recovery window expiration invokes timeout once', () {
    late _ManualTimer timer;
    final coordinator = LiveConnectionRecoveryCoordinator(
      window: const Duration(seconds: 10),
      timerFactory: (duration, callback) =>
          timer = _ManualTimer(duration, callback),
    );
    var timeouts = 0;

    coordinator.begin(onTimeout: () => timeouts++);
    timer.fire();
    timer.fire();

    expect(timeouts, 1);
    expect(coordinator.active, isFalse);
  });

  test('repeated disconnect transitions reuse one timer', () {
    final timers = <_ManualTimer>[];
    final coordinator = LiveConnectionRecoveryCoordinator(
      window: const Duration(seconds: 10),
      timerFactory: (duration, callback) {
        final timer = _ManualTimer(duration, callback);
        timers.add(timer);
        return timer;
      },
    );

    expect(coordinator.begin(onTimeout: () {}), isTrue);
    expect(coordinator.begin(onTimeout: () {}), isFalse);
    expect(timers, hasLength(1));
  });

  test('terminal failure cancels an active recovery timer', () {
    late _ManualTimer timer;
    final coordinator = LiveConnectionRecoveryCoordinator(
      window: const Duration(seconds: 10),
      timerFactory: (duration, callback) =>
          timer = _ManualTimer(duration, callback),
    );
    var timeouts = 0;
    coordinator.begin(onTimeout: () => timeouts++);

    coordinator.cancel();
    timer.fire();

    expect(timeouts, 0);
    expect(coordinator.active, isFalse);
  });

  test('manual stop and lifecycle stop cancellation are idempotent', () {
    late _ManualTimer timer;
    final coordinator = LiveConnectionRecoveryCoordinator(
      window: const Duration(seconds: 10),
      timerFactory: (duration, callback) =>
          timer = _ManualTimer(duration, callback),
    );
    var timeouts = 0;
    coordinator.begin(onTimeout: () => timeouts++);

    coordinator.cancel(); // Manual stop.
    coordinator.cancel(); // App lifecycle callback racing with stop.
    timer.fire();

    expect(timeouts, 0);
    expect(coordinator.active, isFalse);
  });

  test('terminal reconnection budget permits one bounded attempt', () {
    final budget = LiveTerminalReconnectBudget();

    budget.resetForUserStart();
    expect(budget.begin(), isTrue);
    expect(budget.begin(), isFalse, reason: 'parallel callbacks must coalesce');
    budget.finish();

    expect(budget.attempts, 1);
    expect(budget.exhausted, isTrue);
    expect(
      budget.begin(),
      isFalse,
      reason: 'success must not reset the budget',
    );
  });

  test('terminal reconnection budget resets only for a new user start', () {
    final budget = LiveTerminalReconnectBudget();
    budget.resetForUserStart();
    expect(budget.begin(), isTrue);
    budget.cancel();
    expect(budget.begin(), isFalse);

    budget.resetForUserStart();
    expect(budget.begin(), isTrue);
    expect(budget.attempts, 1);
  });
}

class _ManualTimer implements Timer {
  _ManualTimer(this.duration, this._callback);

  final Duration duration;
  final void Function() _callback;
  bool _active = true;

  void fire() {
    if (!_active) return;
    _active = false;
    _callback();
  }

  @override
  bool get isActive => _active;

  @override
  int get tick => _active ? 0 : 1;

  @override
  void cancel() => _active = false;
}
