import 'package:flutter/foundation.dart';

typedef VoiceSessionRelease = Future<void> Function();

class VoiceSessionGate extends ChangeNotifier {
  Object? _owner;
  VoiceSessionRelease? _onPreempt;

  bool get isAvailable => _owner == null;

  bool isOwnedBy(Object owner) => identical(_owner, owner);

  Future<bool> acquire(
    Object owner, {
    required VoiceSessionRelease onPreempt,
    bool preemptExisting = false,
  }) async {
    if (identical(_owner, owner)) {
      _onPreempt = onPreempt;
      return true;
    }

    if (_owner != null && !preemptExisting) return false;

    final previousRelease = _onPreempt;
    _owner = owner;
    _onPreempt = onPreempt;
    notifyListeners();

    if (previousRelease != null) {
      try {
        await previousRelease();
      } catch (_) {}
    }

    return identical(_owner, owner);
  }

  void release(Object owner) {
    if (!identical(_owner, owner)) return;
    _owner = null;
    _onPreempt = null;
    notifyListeners();
  }
}
