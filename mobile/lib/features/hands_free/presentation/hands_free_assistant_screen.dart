import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../../core/voice/voice_interaction_coordinator.dart';
import '../../../core/voice/wake_word_coordinator.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/theme/norya_motion.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../../live_camera/presentation/live_camera_view_model.dart';
import 'hands_free_assistant_controller.dart';

class HandsFreeAssistantScreen extends StatelessWidget {
  const HandsFreeAssistantScreen({required this.controller, super.key});

  final HandsFreeAssistantController controller;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        final l10n = AppLocalizations.of(context);
        final theme = Theme.of(context);
        final errorCode = controller.errorCode;
        return NoryaPage(
          maxWidth: 820,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              NoryaHero(
                icon: Icons.hearing_rounded,
                title: l10n.handsFreeAssistantTitle,
                description: l10n.handsFreeAssistantDescription,
              ),
              const SizedBox(height: AppTokens.space24),
              SegmentedButton<HandsFreeAssistantMode>(
                key: const Key('handsFreeModeSelector'),
                segments: [
                  ButtonSegment(
                    value: HandsFreeAssistantMode.memory,
                    icon: const Icon(Icons.history),
                    label: Text(l10n.handsFreeMemoryMode),
                  ),
                  ButtonSegment(
                    value: HandsFreeAssistantMode.live,
                    icon: const Icon(Icons.videocam),
                    label: Text(l10n.handsFreeLiveMode),
                  ),
                ],
                selected: {controller.mode},
                onSelectionChanged: controller.transitioning
                    ? null
                    : (selection) =>
                          unawaited(controller.setMode(selection.first)),
              ),
              const SizedBox(height: 12),
              Text(
                controller.mode == HandsFreeAssistantMode.memory
                    ? l10n.handsFreeMemoryDescription
                    : l10n.handsFreeLiveDescription,
                style: theme.textTheme.bodyLarge,
              ),
              const SizedBox(height: AppTokens.space24),
              Semantics(
                key: const Key('handsFreeStartStopButton'),
                container: true,
                excludeSemantics: true,
                button: true,
                label: controller.running
                    ? l10n.stopHandsFree
                    : l10n.startHandsFree,
                hint: controller.running
                    ? l10n.stopHandsFreeHint
                    : l10n.startHandsFreeHint,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(minHeight: 76),
                  child: FilledButton.icon(
                    onPressed: controller.transitioning
                        ? null
                        : controller.running
                        ? controller.stop
                        : controller.start,
                    icon: controller.transitioning
                        ? const SizedBox.square(
                            dimension: 28,
                            child: CircularProgressIndicator(strokeWidth: 3),
                          )
                        : Icon(
                            controller.running
                                ? Icons.stop_circle_outlined
                                : Icons.play_circle_outline,
                            size: 32,
                          ),
                    label: Text(
                      controller.running
                          ? l10n.stopHandsFree
                          : l10n.startHandsFree,
                      style: theme.textTheme.titleLarge,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: AppTokens.space24),
              _VoiceStateOrb(
                active: _microphoneActive,
                label: _microphoneActive
                    ? l10n.microphoneActive
                    : l10n.microphoneInactive,
                icon: _microphoneActive
                    ? Icons.mic_rounded
                    : Icons.hearing_rounded,
              ),
              const SizedBox(height: 20),
              Semantics(
                liveRegion: true,
                label: _status(l10n),
                child: StatusBanner(
                  message: _status(l10n),
                  kind: errorCode != null
                      ? StatusBannerKind.error
                      : controller.wakeWordCoordinator.state ==
                            WakeWordState.listening
                      ? StatusBannerKind.info
                      : controller.running
                      ? StatusBannerKind.success
                      : StatusBannerKind.warning,
                ),
              ),
              const SizedBox(height: 16),
              NoryaPanel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      l10n.handsFreeWakeGuidance,
                      style: theme.textTheme.titleLarge?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      l10n.handsFreeVoiceCommandsHelp,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 16),
                    _ActivityRow(
                      icon: _microphoneActive
                          ? Icons.mic
                          : Icons.mic_off_outlined,
                      label: _microphoneActive
                          ? l10n.microphoneActive
                          : l10n.microphoneInactive,
                      active: _microphoneActive,
                    ),
                    if (controller.mode == HandsFreeAssistantMode.live) ...[
                      const SizedBox(height: 12),
                      _ActivityRow(
                        icon: _cameraActive
                            ? Icons.videocam
                            : Icons.videocam_off_outlined,
                        label: _cameraStatus(l10n),
                        active: _cameraActive,
                      ),
                      const SizedBox(height: 12),
                      _ActivityRow(
                        icon:
                            controller
                                .cameraController
                                .proactiveObservationsEnabled
                            ? Icons.record_voice_over
                            : Icons.voice_over_off_outlined,
                        label:
                            controller
                                    .cameraController
                                    .proactiveObservationsErrorCode !=
                                null
                            ? l10n.proactiveObservationsUnavailable
                            : controller
                                  .cameraController
                                  .proactiveObservationsEnabled
                            ? l10n.proactiveObservationsEnabled
                            : l10n.proactiveObservationsDisabled,
                        active: controller
                            .cameraController
                            .proactiveObservationsActive,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        l10n.proactiveObservationsDisclaimer,
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ],
                ),
              ),
              if (controller.loading) ...[
                const SizedBox(height: 20),
                Semantics(
                  liveRegion: true,
                  label: l10n.handsFreePreparingAnswer,
                  child: NoryaPanel(
                    child: Row(
                      children: [
                        const SizedBox.square(
                          dimension: 28,
                          child: CircularProgressIndicator(strokeWidth: 3),
                        ),
                        const SizedBox(width: 16),
                        Expanded(child: Text(l10n.handsFreePreparingAnswer)),
                      ],
                    ),
                  ),
                ),
              ],
              const SizedBox(height: 28),
              Text(
                l10n.handsFreeConversationTranscript,
                style: theme.textTheme.headlineSmall,
              ),
              const SizedBox(height: 12),
              _TranscriptCard(
                icon: Icons.mic_none,
                title: l10n.recognizedQuestion,
                value: controller.question.isEmpty
                    ? l10n.noRecognizedQuestion
                    : controller.question,
                textDirection: controller.languageCode == 'ar'
                    ? TextDirection.rtl
                    : TextDirection.ltr,
              ),
              const SizedBox(height: 12),
              _TranscriptCard(
                icon: Icons.record_voice_over,
                title: l10n.answer,
                value: controller.answer ?? l10n.noHandsFreeAnswer,
                textDirection: controller.languageCode == 'ar'
                    ? TextDirection.rtl
                    : TextDirection.ltr,
              ),
              if (controller.uncertain) ...[
                const SizedBox(height: 12),
                StatusBanner(
                  message: l10n.uncertainAnswer,
                  kind: StatusBannerKind.warning,
                ),
              ],
            ],
          ),
        );
      },
    );
  }

  bool get _microphoneActive =>
      controller.wakeWordCoordinator.microphoneActive ||
      (controller.voiceCoordinator.isActiveFor(
            HandsFreeAssistantController.voiceOwner,
          ) &&
          controller.voiceCoordinator.state == VoiceInteractionState.listening);

  bool get _cameraActive =>
      controller.cameraController.state == LiveCameraState.streaming;

  String _status(AppLocalizations l10n) {
    if (controller.errorCode case final code?) {
      return _errorMessage(l10n, code);
    }
    if (controller.transitioning) return l10n.handsFreeTransitioning;
    if (!controller.running) return l10n.handsFreeDisabled;
    return switch (controller.wakeWordCoordinator.state) {
      WakeWordState.disabled => l10n.handsFreeDisabled,
      WakeWordState.standby => l10n.handsFreeStandby,
      WakeWordState.listening => l10n.handsFreeListening,
      WakeWordState.acknowledging => l10n.handsFreeAcknowledging,
      WakeWordState.conversation => l10n.handsFreeConversation,
      WakeWordState.error => l10n.handsFreeError,
    };
  }

  String _cameraStatus(AppLocalizations l10n) {
    return switch (controller.cameraController.state) {
      LiveCameraState.idle => l10n.cameraNotConnected,
      LiveCameraState.starting => l10n.cameraStarting,
      LiveCameraState.connecting => l10n.cameraConnecting,
      LiveCameraState.transportConnected => l10n.cameraTransportConnected,
      LiveCameraState.reconnecting => l10n.cameraReconnecting,
      LiveCameraState.fallingBack => l10n.cameraFallingBack,
      LiveCameraState.streaming => l10n.cameraStreaming,
      LiveCameraState.stopping => l10n.cameraStopping,
      LiveCameraState.error => _errorMessage(
        l10n,
        controller.cameraController.errorCode ?? 'webrtc_failed',
      ),
    };
  }

  String _errorMessage(AppLocalizations l10n, String code) {
    return switch (code) {
      'invalid_backend_url' => l10n.invalidBackendUrl,
      'connection_failed' => l10n.connectionFailed,
      'invalid_response' => l10n.invalidResponse,
      'service_unavailable' => l10n.serviceUnavailable,
      'timeout' => l10n.requestTimedOut,
      'camera_permission_denied' => l10n.cameraPermissionDenied,
      'camera_unavailable' => l10n.cameraUnavailableMessage,
      'webrtc_failed' => l10n.cameraConnectionFailed,
      'media_not_flowing' => l10n.cameraMediaNotFlowing,
      'connection_recovery_failed' => l10n.cameraRecoveryFailed,
      'terminal_reconnect_failed' => l10n.cameraTerminalReconnectFailed,
      'camera_not_ready' => l10n.liveCameraNotReady,
      'live_session_ended' => l10n.liveSessionEnded,
      'question_recovery_failed' => l10n.liveQuestionRecoveryFailed,
      'question_status_uncertain' => l10n.liveQuestionStatusUncertain,
      'device_pairing_required' => l10n.devicePairingRequired,
      'device_credential_rejected' => l10n.deviceCredentialRevoked,
      'provider_not_configured' => l10n.providerNotConfigured,
      'cloud_consent_required' => l10n.providerConsentRequired,
      'provider_spending_limit' => l10n.providerSpendingLimit,
      'provider_rate_limited' => l10n.providerRateLimited,
      'provider_unavailable' => l10n.providerUnavailable,
      'provider_privacy_failure' => l10n.providerPrivacyFailure,
      'provider_invalid_response' => l10n.providerInvalidResponse,
      'microphone_permission_denied' => l10n.microphonePermissionDenied,
      'speech_permission_denied' => l10n.speechRecognitionPermissionDenied,
      'speech_language_unavailable' => l10n.speechLanguageUnavailable,
      'speech_voice_unavailable' => l10n.speechVoiceUnavailable,
      'speech_network_unavailable' => l10n.speechNetworkUnavailable,
      'speech_not_recognized' => l10n.speechNotRecognized,
      'speech_busy' => l10n.speechBusy,
      'speech_playback_failed' => l10n.speechPlaybackFailed,
      'voice_submission_failed' => l10n.voiceSubmissionFailed,
      _ => l10n.requestFailed,
    };
  }
}

class _VoiceStateOrb extends StatelessWidget {
  const _VoiceStateOrb({
    required this.active,
    required this.label,
    required this.icon,
  });

  final bool active;
  final String label;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      liveRegion: true,
      label: label,
      excludeSemantics: true,
      child: Column(
        children: [
          AnimatedContainer(
            duration: NoryaMotion.emphasized(context),
            curve: Curves.easeOutCubic,
            width: active ? 148 : 132,
            height: active ? 148 : 132,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: active ? scheme.primary : scheme.surfaceContainerHighest,
              border: Border.all(
                color: active ? context.norya.halo : scheme.outline,
                width: active ? 10 : 2,
              ),
              boxShadow: active
                  ? [
                      BoxShadow(
                        color: context.norya.halo.withValues(alpha: 0.24),
                        blurRadius: 0,
                        spreadRadius: 14,
                      ),
                    ]
                  : null,
            ),
            child: Icon(
              icon,
              size: 48,
              color: active ? scheme.onPrimary : scheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: AppTokens.space20),
          Text(
            label,
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ],
      ),
    );
  }
}

class _ActivityRow extends StatelessWidget {
  const _ActivityRow({
    required this.icon,
    required this.label,
    required this.active,
  });

  final IconData icon;
  final String label;
  final bool active;

  @override
  Widget build(BuildContext context) {
    final color = active
        ? Theme.of(context).colorScheme.primary
        : Theme.of(context).colorScheme.onSurfaceVariant;
    return Semantics(
      liveRegion: true,
      label: label,
      child: Row(
        children: [
          Icon(icon, color: color),
          const SizedBox(width: 12),
          Expanded(child: Text(label)),
        ],
      ),
    );
  }
}

class _TranscriptCard extends StatelessWidget {
  const _TranscriptCard({
    required this.icon,
    required this.title,
    required this.value,
    required this.textDirection,
  });

  final IconData icon;
  final String title;
  final String value;
  final TextDirection textDirection;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      container: true,
      label: '$title. $value',
      child: NoryaPanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(icon, color: Theme.of(context).colorScheme.primary),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    title,
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              value,
              textDirection: textDirection,
              style: Theme.of(context).textTheme.bodyLarge
                  ?.copyWith(height: 1.45),
            ),
          ],
        ),
      ),
    );
  }
}
