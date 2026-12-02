import 'dart:async';

typedef RecoveryTimerFactory = Timer Function(
  Duration duration,
  void Function() callback,
);

/// Owns the single bounded recovery timer used by a live camera session.
///
/// It intentionally does not renegotiate or create a second peer connection.
/// Existing WebRTC consent checks and ICE connectivity remain authoritative.
class LiveConnectionRecoveryCoordinator {
  LiveConnectionRecoveryCoordinator({
    required this.window,
    RecoveryTimerFactory? timerFactory,
  }) : _timerFactory = timerFactory ?? Timer.new;

  final Duration window;
  final RecoveryTimerFactory _timerFactory;
  Timer? _timer;

  bool get active => _timer?.isActive ?? false;

  bool begin({required void Function() onTimeout}) {
    if (active) return false;
    _timer?.cancel();
    _timer = _timerFactory(window, () {
      _timer = null;
      onTimeout();
    });
    return true;
  }

  bool recovered() {
    if (!active) return false;
    cancel();
    return true;
  }

  void cancel() {
    _timer?.cancel();
    _timer = null;
  }
}

/// Enforces a single fresh-negotiation attempt for one user-started run.
///
/// The budget resets only when the user explicitly starts a new camera run;
/// successful automatic reconnection does not reset it. This prevents a bad
/// network from creating an unbounded reconnect loop.
class LiveTerminalReconnectBudget {
  LiveTerminalReconnectBudget({this.maximumAttempts = 1})
    : assert(maximumAttempts > 0);

  final int maximumAttempts;
  int _attempts = 0;
  bool _active = false;

  int get attempts => _attempts;
  bool get active => _active;
  bool get exhausted => _attempts >= maximumAttempts;

  void resetForUserStart() {
    _attempts = 0;
    _active = false;
  }

  bool begin() {
    if (_active || exhausted) return false;
    _active = true;
    _attempts += 1;
    return true;
  }

  void finish() => _active = false;

  void cancel() => _active = false;
}
