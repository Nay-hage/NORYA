import '../domain/proactive_observation.dart';
import 'live_session.dart';

abstract class ProactiveObservationApi {
  Future<ProactiveObservationState> configureProactiveObservations({
    required LiveSession session,
    required bool enabled,
  });

  Future<ProactiveObservationPollResult> pollProactiveObservations({
    required LiveSession session,
    required int afterSequence,
    required int waitSeconds,
  });
}
