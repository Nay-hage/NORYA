enum ProactiveObservationCategory { person, chair, vehicle }

enum ProactiveObservationPosition { left, center, right }

class ProactiveObservationEvent {
  const ProactiveObservationEvent({
    required this.sequence,
    required this.category,
    required this.position,
    required this.observedAt,
    required this.expiresAt,
  });

  factory ProactiveObservationEvent.fromJson(Map<String, dynamic> json) {
    final sequence = json['sequence'];
    final category = json['category'];
    final position = json['position'];
    final observedAt = json['observed_at'];
    final expiresAt = json['expires_at'];
    if (sequence is! int || sequence < 1) {
      throw const FormatException('Invalid observation sequence');
    }
    if (category is! String || position is! String) {
      throw const FormatException('Invalid observation category or position');
    }
    if (observedAt is! String || expiresAt is! String) {
      throw const FormatException('Invalid observation timestamps');
    }

    return ProactiveObservationEvent(
      sequence: sequence,
      category: ProactiveObservationCategory.values.byName(category),
      position: ProactiveObservationPosition.values.byName(position),
      observedAt: DateTime.parse(observedAt).toUtc(),
      expiresAt: DateTime.parse(expiresAt).toUtc(),
    );
  }

  final int sequence;
  final ProactiveObservationCategory category;
  final ProactiveObservationPosition position;
  final DateTime observedAt;
  final DateTime expiresAt;

  bool isExpiredAt(DateTime value) => !value.toUtc().isBefore(expiresAt);
}

class ProactiveObservationState {
  const ProactiveObservationState({
    required this.enabled,
    required this.sequence,
  });

  factory ProactiveObservationState.fromJson(Map<String, dynamic> json) {
    final enabled = json['enabled'];
    final sequence = json['sequence'];
    if (enabled is! bool || sequence is! int || sequence < 0) {
      throw const FormatException('Invalid proactive observation state');
    }
    return ProactiveObservationState(enabled: enabled, sequence: sequence);
  }

  final bool enabled;
  final int sequence;
}

class ProactiveObservationPollResult {
  const ProactiveObservationPollResult({
    required this.enabled,
    required this.sequence,
    required this.event,
  });

  factory ProactiveObservationPollResult.fromJson(Map<String, dynamic> json) {
    final state = ProactiveObservationState.fromJson(json);
    final rawEvent = json['event'];
    if (rawEvent != null && rawEvent is! Map<String, dynamic>) {
      throw const FormatException('Invalid proactive observation event');
    }
    return ProactiveObservationPollResult(
      enabled: state.enabled,
      sequence: state.sequence,
      event: rawEvent == null
          ? null
          : ProactiveObservationEvent.fromJson(rawEvent),
    );
  }

  final bool enabled;
  final int sequence;
  final ProactiveObservationEvent? event;
}
