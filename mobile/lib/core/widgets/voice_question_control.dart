import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../l10n/generated/app_localizations.dart';
import '../voice/voice_interaction_coordinator.dart';
import 'status_banner.dart';

class VoiceQuestionControl extends StatelessWidget {
  const VoiceQuestionControl({
    required this.coordinator,
    required this.owner,
    required this.enabled,
    required this.onStart,
    super.key,
  });

  final VoiceInteractionCoordinator coordinator;
  final String owner;
  final bool enabled;
  final Future<void> Function() onStart;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final active = coordinator.isActiveFor(owner);
    final state = active ? coordinator.state : VoiceInteractionState.idle;
    final listening = state == VoiceInteractionState.listening;
    final processing = state == VoiceInteractionState.processing;
    final speaking = state == VoiceInteractionState.speaking;
    final canUse = listening || speaking || (enabled && !processing);
    final label = listening
        ? l10n.cancelVoiceQuestion
        : speaking
        ? l10n.askAnotherVoiceQuestion
        : l10n.askByVoice;
    final hint = listening
        ? l10n.cancelVoiceQuestionHint
        : speaking
        ? l10n.askAnotherVoiceQuestionHint
        : l10n.askByVoiceHint;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          button: true,
          label: label,
          hint: hint,
          enabled: canUse,
          excludeSemantics: true,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 64),
            child: FilledButton.icon(
              key: Key('${owner}VoiceButton'),
              onPressed: canUse
                  ? () {
                      if (listening) {
                        unawaited(coordinator.cancel(owner: owner));
                      } else {
                        unawaited(onStart());
                      }
                    }
                  : null,
              icon: Icon(listening ? Icons.mic : Icons.mic_none),
              label: Text(label),
            ),
          ),
        ),
        if (active && state != VoiceInteractionState.idle) ...[
          const SizedBox(height: 12),
          Semantics(
            liveRegion: true,
            container: true,
            label: _status(l10n, state),
            excludeSemantics: true,
            child: StatusBanner(
              message: _status(l10n, state),
              kind: state == VoiceInteractionState.error
                  ? StatusBannerKind.error
                  : StatusBannerKind.info,
            ),
          ),
        ],
        if (speaking) ...[
          const SizedBox(height: 12),
          OutlinedButton.icon(
            key: Key('${owner}StopSpeechButton'),
            onPressed: () => unawaited(coordinator.stopSpeaking()),
            icon: const Icon(Icons.stop_circle_outlined),
            label: Text(l10n.stopSpeaking),
          ),
        ],
      ],
    );
  }

  String _status(AppLocalizations l10n, VoiceInteractionState state) {
    return switch (state) {
      VoiceInteractionState.listening => l10n.voiceListening,
      VoiceInteractionState.processing => l10n.voiceProcessing,
      VoiceInteractionState.speaking => l10n.voiceSpeaking,
      VoiceInteractionState.error => _error(
        l10n,
        coordinator.errorCode ?? 'voice_interaction_failed',
      ),
      VoiceInteractionState.idle => '',
    };
  }

  String _error(AppLocalizations l10n, String code) {
    return switch (code) {
      'microphone_permission_denied' => l10n.microphonePermissionDenied,
      'speech_permission_denied' => l10n.speechRecognitionPermissionDenied,
      'speech_language_unavailable' => l10n.speechLanguageUnavailable,
      'speech_voice_unavailable' => l10n.speechVoiceUnavailable,
      'speech_network_unavailable' => l10n.speechNetworkUnavailable,
      'speech_not_recognized' => l10n.speechNotRecognized,
      'speech_incomplete' => l10n.speechIncomplete,
      'speech_busy' => l10n.speechBusy,
      'speech_playback_failed' => l10n.speechPlaybackFailed,
      'voice_submission_failed' => l10n.voiceSubmissionFailed,
      _ => l10n.voiceInteractionFailed,
    };
  }
}
