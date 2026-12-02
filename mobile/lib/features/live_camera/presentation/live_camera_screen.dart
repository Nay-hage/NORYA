import 'dart:async';

import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:material_ui/material_ui.dart';

import '../../../app/app_controller.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/voice/voice_interaction_coordinator.dart';
import '../../../core/voice/wake_word_coordinator.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../core/widgets/voice_question_control.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../data/live_question_models.dart';
import 'live_camera_view_model.dart';

class LiveCameraScreen extends StatefulWidget {
  const LiveCameraScreen({
    required this.appController,
    required this.voiceCoordinator,
    required this.wakeWordCoordinator,
    this.cameraController,
    super.key,
  });

  final AppController appController;
  final VoiceInteractionCoordinator voiceCoordinator;
  final WakeWordCoordinator wakeWordCoordinator;
  final LiveCameraController? cameraController;

  @override
  State<LiveCameraScreen> createState() => _LiveCameraScreenState();
}

class _LiveCameraScreenState extends State<LiveCameraScreen> {
  static const _voiceOwner = 'liveCameraAsk';
  late final LiveCameraController _cameraController;
  late final bool _ownsController;
  final _questionController = TextEditingController();
  bool _responseFromVoice = false;
  late String _languageCode;

  @override
  void initState() {
    super.initState();
    _ownsController = widget.cameraController == null;
    _cameraController =
        widget.cameraController ??
        LiveCameraViewModel(
          backendAddressProvider: () => widget.appController.backendAddress,
        );
    _languageCode = widget.appController.locale.languageCode;
    widget.appController.addListener(_handleAppControllerChanged);
    widget.wakeWordCoordinator.registerQuestionHandler(
      HandsFreeQuestionTargets.liveCamera,
      HandsFreeQuestionHandler(
        start: _startHandsFreeQuestion,
        cancel: () => widget.voiceCoordinator.cancel(owner: _voiceOwner),
      ),
    );
    unawaited(_cameraController.initialize());
  }

  @override
  void didUpdateWidget(covariant LiveCameraScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.appController != widget.appController) {
      oldWidget.appController.removeListener(_handleAppControllerChanged);
      widget.appController.addListener(_handleAppControllerChanged);
      _handleAppControllerChanged();
    }
  }

  void _handleAppControllerChanged() {
    final languageCode = widget.appController.locale.languageCode;
    if (languageCode == _languageCode) return;
    _languageCode = languageCode;
    unawaited(widget.voiceCoordinator.cancel(owner: _voiceOwner));
    _questionController.clear();
    _cameraController.clearQuestion();
    if (!mounted) return;
    setState(() => _responseFromVoice = false);
  }

  @override
  void dispose() {
    widget.wakeWordCoordinator.unregisterQuestionHandler(
      HandsFreeQuestionTargets.liveCamera,
    );
    widget.appController.removeListener(_handleAppControllerChanged);
    unawaited(widget.voiceCoordinator.cancel(owner: _voiceOwner));
    _questionController.dispose();
    if (_ownsController) unawaited(_cameraController.shutdown());
    super.dispose();
  }

  Future<VoiceQuestionAnswer?> _submitQuestion({
    String? questionOverride,
    bool fromVoice = false,
  }) async {
    FocusManager.instance.primaryFocus?.unfocus();
    _responseFromVoice = fromVoice;
    await _cameraController.askQuestion(
      questionOverride ?? _questionController.text,
      _languageCode,
    );
    final response = _cameraController.questionResponse;
    if (response == null) return null;
    return VoiceQuestionAnswer(
      answer: response.answer,
      language: response.language,
    );
  }

  Future<void> _startVoiceQuestion() {
    return widget.voiceCoordinator.startQuestion(
      owner: _voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: (question, _) =>
          _submitQuestion(questionOverride: question, fromVoice: true),
      submissionErrorCode: () => _cameraController.questionErrorCode,
    );
  }

  Future<void> _startHandsFreeQuestion(String? initialUtterance) {
    return widget.voiceCoordinator.startQuestionAndWait(
      owner: _voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: (question, _) =>
          _submitQuestion(questionOverride: question, fromVoice: true),
      submissionErrorCode: () => _cameraController.questionErrorCode,
      initialQuestion: initialUtterance,
    );
  }

  void _updateTranscript(String transcript) {
    _questionController.value = TextEditingValue(
      text: transcript,
      selection: TextSelection.collapsed(offset: transcript.length),
    );
  }

  Future<void> _stopCamera() async {
    await widget.voiceCoordinator.cancel(owner: _voiceOwner);
    await _cameraController.stop();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([
        _cameraController,
        widget.voiceCoordinator,
      ]),
      builder: (context, _) {
        final l10n = AppLocalizations.of(context);
        final theme = Theme.of(context);
        final (status, statusKind) = _status(l10n);
        final voiceBusy =
            widget.voiceCoordinator.isActiveFor(_voiceOwner) &&
            widget.voiceCoordinator.state != VoiceInteractionState.idle &&
            widget.voiceCoordinator.state != VoiceInteractionState.error;

        return NoryaPage(
          maxWidth: 900,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              NoryaHero(
                icon: Icons.videocam_rounded,
                title: l10n.liveCameraTitle,
                description: l10n.liveCameraPrivacy,
              ),
              const SizedBox(height: AppTokens.space24),
              StatusBanner(message: status, kind: statusKind),
              const SizedBox(height: 12),
              _buildProactiveObservationIndicator(l10n, theme),
              const SizedBox(height: AppTokens.space16),
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  FilledButton.icon(
                    onPressed: _cameraController.canStart
                        ? _cameraController.start
                        : null,
                    icon: const Icon(Icons.play_arrow_rounded),
                    label: Text(l10n.startCamera),
                  ),
                  OutlinedButton.icon(
                    onPressed: _cameraController.canStop ? _stopCamera : null,
                    icon: const Icon(Icons.stop_rounded),
                    label: Text(l10n.stopCamera),
                  ),
                ],
              ),
              const SizedBox(height: AppTokens.space24),
              Semantics(
                label: _cameraController.hasPreview
                    ? l10n.cameraPlaceholder
                    : '${l10n.cameraPlaceholder}. ${l10n.cameraNotConnected}',
                image: true,
                child: AspectRatio(
                  aspectRatio: 9 / 16,
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(
                      AppTokens.radiusFeature,
                    ),
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerHighest,
                        border: Border.all(
                          color: theme.colorScheme.outline,
                          width: 2,
                        ),
                      ),
                      child: _buildPreview(theme, l10n),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Text(l10n.liveCameraPrivacy, style: theme.textTheme.bodyLarge),
              const SizedBox(height: 32),
              const Divider(),
              const SizedBox(height: 24),
              Text(
                l10n.liveQuestionTitle,
                style: theme.textTheme.headlineSmall,
              ),
              const SizedBox(height: 8),
              Text(
                l10n.liveQuestionDescription,
                style: theme.textTheme.bodyLarge,
              ),
              const SizedBox(height: 20),
              TextField(
                key: const Key('liveQuestionField'),
                controller: _questionController,
                textDirection: _languageCode == 'ar'
                    ? TextDirection.rtl
                    : TextDirection.ltr,
                enabled:
                    _cameraController.state == LiveCameraState.streaming &&
                    !_cameraController.questionLoading,
                minLines: 2,
                maxLines: 4,
                textInputAction: TextInputAction.done,
                onSubmitted: _cameraController.canAskQuestion && !voiceBusy
                    ? (_) => _submitQuestion()
                    : null,
                decoration: InputDecoration(
                  labelText: l10n.questionLabel,
                  hintText: l10n.liveQuestionHint,
                  alignLabelWithHint: true,
                  prefixIcon: const Padding(
                    padding: EdgeInsets.only(bottom: 32),
                    child: Icon(Icons.question_answer_outlined),
                  ),
                ),
              ),
              const SizedBox(height: 16),
              VoiceQuestionControl(
                coordinator: widget.voiceCoordinator,
                owner: _voiceOwner,
                enabled: _cameraController.canAskQuestion,
                onStart: _startVoiceQuestion,
              ),
              const SizedBox(height: 20),
              FilledButton.icon(
                onPressed: _cameraController.canAskQuestion && !voiceBusy
                    ? () => _submitQuestion()
                    : null,
                icon: const Icon(Icons.auto_awesome),
                label: Text(l10n.askLiveButton),
              ),
              if (_cameraController.questionLoading) ...[
                const SizedBox(height: 24),
                Semantics(
                  liveRegion: true,
                  label: l10n.liveAskingStatus,
                  child: NoryaPanel(
                    child: Row(
                      children: [
                        const SizedBox.square(
                          dimension: 28,
                          child: CircularProgressIndicator(strokeWidth: 3),
                        ),
                        const SizedBox(width: 16),
                        Expanded(child: Text(l10n.liveAskingStatus)),
                      ],
                    ),
                  ),
                ),
              ],
              if (_cameraController.questionErrorCode case final code?) ...[
                const SizedBox(height: 24),
                StatusBanner(
                  message: _questionErrorMessage(l10n, code),
                  kind: StatusBannerKind.error,
                ),
              ],
              if (_cameraController.questionResponse case final response?) ...[
                const SizedBox(height: 24),
                _LiveAnswerCard(
                  response: response,
                  announce: !_responseFromVoice,
                ),
              ],
            ],
          ),
        );
      },
    );
  }

  Widget _buildPreview(ThemeData theme, AppLocalizations l10n) {
    final renderer = _cameraController.renderer;
    if (_cameraController.hasPreview && renderer != null) {
      return RTCVideoView(
        renderer,
        objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitContain,
      );
    }
    return Column(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(
          Icons.videocam_off_outlined,
          size: 72,
          color: theme.colorScheme.onSurfaceVariant,
        ),
        const SizedBox(height: 16),
        Text(
          l10n.cameraPlaceholder,
          textAlign: TextAlign.center,
          style: theme.textTheme.headlineSmall,
        ),
        const SizedBox(height: 8),
        Text(
          l10n.cameraNotConnected,
          style: theme.textTheme.titleMedium?.copyWith(
            color: theme.colorScheme.error,
            fontWeight: FontWeight.w700,
          ),
        ),
      ],
    );
  }

  Widget _buildProactiveObservationIndicator(
    AppLocalizations l10n,
    ThemeData theme,
  ) {
    final hasError = _cameraController.proactiveObservationsErrorCode != null;
    final enabled = _cameraController.proactiveObservationsEnabled;
    final label = hasError
        ? l10n.proactiveObservationsUnavailable
        : enabled
        ? l10n.proactiveObservationsEnabled
        : l10n.proactiveObservationsDisabled;
    final color = hasError
        ? theme.colorScheme.error
        : enabled
        ? theme.colorScheme.primary
        : theme.colorScheme.onSurfaceVariant;
    return Semantics(
      container: true,
      liveRegion: true,
      label: '$label. ${l10n.proactiveObservationsDisclaimer}',
      child: NoryaPanel(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Icon(
              hasError
                  ? Icons.error_outline
                  : enabled
                  ? Icons.record_voice_over
                  : Icons.voice_over_off_outlined,
              color: color,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    label,
                    style: theme.textTheme.titleSmall?.copyWith(color: color),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    l10n.proactiveObservationsDisclaimer,
                    style: theme.textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  (String, StatusBannerKind) _status(AppLocalizations l10n) {
    return switch (_cameraController.state) {
      LiveCameraState.idle => (
        l10n.streamingNotConnectedExplanation,
        StatusBannerKind.warning,
      ),
      LiveCameraState.starting => (l10n.cameraStarting, StatusBannerKind.info),
      LiveCameraState.connecting => (
        l10n.cameraConnecting,
        StatusBannerKind.info,
      ),
      LiveCameraState.transportConnected => (
        l10n.cameraTransportConnected,
        StatusBannerKind.info,
      ),
      LiveCameraState.reconnecting => (
        l10n.cameraReconnecting,
        StatusBannerKind.warning,
      ),
      LiveCameraState.fallingBack => (
        l10n.cameraFallingBack,
        StatusBannerKind.warning,
      ),
      LiveCameraState.streaming => (
        l10n.cameraStreaming,
        StatusBannerKind.success,
      ),
      LiveCameraState.stopping => (l10n.cameraStopping, StatusBannerKind.info),
      LiveCameraState.error => (_errorMessage(l10n), StatusBannerKind.error),
    };
  }

  String _errorMessage(AppLocalizations l10n) {
    return switch (_cameraController.errorCode) {
      'invalid_backend_url' => l10n.invalidBackendUrl,
      'camera_permission_denied' => l10n.cameraPermissionDenied,
      'camera_unavailable' => l10n.cameraUnavailableMessage,
      'timeout' => l10n.requestTimedOut,
      'connection_failed' => l10n.connectionFailed,
      'invalid_response' => l10n.invalidResponse,
      'service_unavailable' => l10n.serviceUnavailable,
      'media_not_flowing' => l10n.cameraMediaNotFlowing,
      'connection_recovery_failed' => l10n.cameraRecoveryFailed,
      'terminal_reconnect_failed' => l10n.cameraTerminalReconnectFailed,
      'device_pairing_required' => l10n.devicePairingRequired,
      'device_credential_rejected' => l10n.deviceCredentialRevoked,
      _ => l10n.cameraConnectionFailed,
    };
  }

  String _questionErrorMessage(AppLocalizations l10n, String code) {
    return switch (code) {
      'empty_question' => l10n.askEmpty,
      'camera_not_ready' => l10n.liveCameraNotReady,
      'session_ended' => l10n.liveSessionEnded,
      'question_recovery_failed' => l10n.liveQuestionRecoveryFailed,
      'question_status_uncertain' => l10n.liveQuestionStatusUncertain,
      'connection_failed' => l10n.connectionFailed,
      'invalid_response' => l10n.invalidResponse,
      'service_unavailable' => l10n.serviceUnavailable,
      'provider_not_configured' => l10n.providerNotConfigured,
      'cloud_consent_required' => l10n.providerConsentRequired,
      'provider_spending_limit' => l10n.providerSpendingLimit,
      'provider_rate_limited' => l10n.providerRateLimited,
      'provider_unavailable' => l10n.providerUnavailable,
      'provider_privacy_failure' => l10n.providerPrivacyFailure,
      'provider_invalid_response' => l10n.providerInvalidResponse,
      'timeout' => l10n.requestTimedOut,
      _ => l10n.requestFailed,
    };
  }
}

class _LiveAnswerCard extends StatelessWidget {
  const _LiveAnswerCard({required this.response, required this.announce});

  final LiveQuestionResponse response;
  final bool announce;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    return Semantics(
      liveRegion: announce,
      container: true,
      child: NoryaPanel(
        emphasis: true,
        padding: const EdgeInsets.all(AppTokens.space24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Icon(Icons.record_voice_over, color: theme.colorScheme.primary),
                const SizedBox(width: 12),
                Text(l10n.answer, style: theme.textTheme.headlineSmall),
              ],
            ),
            const SizedBox(height: 16),
            SelectionArea(
              child: Text(
                response.answer,
                textDirection: response.language == 'ar'
                    ? TextDirection.rtl
                    : TextDirection.ltr,
                style: theme.textTheme.titleLarge?.copyWith(height: 1.5),
              ),
            ),
            if (response.uncertain) ...[
              const SizedBox(height: 16),
              StatusBanner(
                message: l10n.uncertainAnswer,
                kind: StatusBannerKind.warning,
              ),
            ],
            const SizedBox(height: 20),
            Text(
              l10n.liveEvidenceCapturedAt(response.evidence.capturedAt),
              style: theme.textTheme.bodyLarge,
            ),
            if (response.evidence.frameId case final frameId?)
              Text(
                l10n.liveEvidenceFrame(frameId),
                style: theme.textTheme.bodyMedium,
              ),
          ],
        ),
      ),
    );
  }
}
