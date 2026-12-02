import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../../app/app_controller.dart';
import '../../../core/api/ask_models.dart';
import '../../../core/api/fast_api_client.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/voice/voice_interaction_coordinator.dart';
import '../../../core/voice/wake_word_coordinator.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../core/widgets/voice_question_control.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../data/historical_ask_service.dart';

class AskAiScreen extends StatefulWidget {
  const AskAiScreen({
    required this.controller,
    required this.voiceCoordinator,
    required this.wakeWordCoordinator,
    this.clientFactory,
    super.key,
  });

  final AppController controller;
  final VoiceInteractionCoordinator voiceCoordinator;
  final WakeWordCoordinator wakeWordCoordinator;
  final FastApiClient Function(String baseUrl)? clientFactory;

  @override
  State<AskAiScreen> createState() => _AskAiScreenState();
}

class _AskAiScreenState extends State<AskAiScreen> {
  static const _voiceOwner = 'historicalAsk';
  final _questionController = TextEditingController();
  bool _loading = false;
  AskResponse? _response;
  String? _errorCode;
  bool _responseFromVoice = false;
  late String _languageCode;
  late HistoricalAskService _askService;
  int _requestGeneration = 0;

  @override
  void initState() {
    super.initState();
    _languageCode = widget.controller.locale.languageCode;
    _askService = HistoricalAskService(
      controller: widget.controller,
      clientFactory: widget.clientFactory,
    );
    widget.controller.addListener(_handleControllerChanged);
    widget.wakeWordCoordinator.registerQuestionHandler(
      HandsFreeQuestionTargets.historical,
      HandsFreeQuestionHandler(
        start: _startHandsFreeQuestion,
        cancel: () => widget.voiceCoordinator.cancel(owner: _voiceOwner),
      ),
    );
  }

  @override
  void didUpdateWidget(covariant AskAiScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.controller != widget.controller) {
      oldWidget.controller.removeListener(_handleControllerChanged);
      widget.controller.addListener(_handleControllerChanged);
      _handleControllerChanged();
    }
    if (oldWidget.controller != widget.controller ||
        oldWidget.clientFactory != widget.clientFactory) {
      _askService = HistoricalAskService(
        controller: widget.controller,
        clientFactory: widget.clientFactory,
      );
    }
  }

  void _handleControllerChanged() {
    final languageCode = widget.controller.locale.languageCode;
    if (languageCode == _languageCode) return;
    _languageCode = languageCode;
    _requestGeneration++;
    unawaited(widget.voiceCoordinator.cancel(owner: _voiceOwner));
    _questionController.clear();
    if (!mounted) return;
    setState(() {
      _loading = false;
      _response = null;
      _errorCode = null;
      _responseFromVoice = false;
    });
  }

  @override
  void dispose() {
    widget.wakeWordCoordinator.unregisterQuestionHandler(
      HandsFreeQuestionTargets.historical,
    );
    widget.controller.removeListener(_handleControllerChanged);
    unawaited(widget.voiceCoordinator.cancel(owner: _voiceOwner));
    _questionController.dispose();
    super.dispose();
  }

  Future<VoiceQuestionAnswer?> _submit({
    String? questionOverride,
    bool fromVoice = false,
  }) async {
    if (_loading) return null;
    FocusManager.instance.primaryFocus?.unfocus();
    final question = (questionOverride ?? _questionController.text).trim();
    if (question.isEmpty) {
      setState(() => _errorCode = 'empty_question');
      return null;
    }
    if (!widget.controller.hasBackendAddress) {
      setState(() => _errorCode = 'invalid_backend_url');
      return null;
    }
    final generation = ++_requestGeneration;
    final language = _languageCode;

    setState(() {
      _loading = true;
      _errorCode = null;
      _response = null;
      _responseFromVoice = fromVoice;
    });

    try {
      final response = await _askService.ask(question, language);
      if (!mounted || generation != _requestGeneration) return null;
      setState(() => _response = response);
      return VoiceQuestionAnswer(
        answer: response.answer,
        language: response.language,
      );
    } on ApiException catch (error) {
      if (!mounted || generation != _requestGeneration) return null;
      setState(() => _errorCode = error.code);
      return null;
    } finally {
      if (mounted && generation == _requestGeneration) {
        setState(() => _loading = false);
      }
    }
  }

  Future<void> _startVoiceQuestion() {
    return widget.voiceCoordinator.startQuestion(
      owner: _voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: (question, _) =>
          _submit(questionOverride: question, fromVoice: true),
    );
  }

  Future<void> _startHandsFreeQuestion(String? initialUtterance) {
    return widget.voiceCoordinator.startQuestionAndWait(
      owner: _voiceOwner,
      language: _languageCode,
      onTranscript: _updateTranscript,
      onSubmit: (question, _) =>
          _submit(questionOverride: question, fromVoice: true),
      initialQuestion: initialUtterance,
    );
  }

  void _updateTranscript(String transcript) {
    _questionController.value = TextEditingValue(
      text: transcript,
      selection: TextSelection.collapsed(offset: transcript.length),
    );
  }

  String _localizedError(AppLocalizations l10n, String code) {
    return switch (code) {
      'empty_question' => l10n.askEmpty,
      'invalid_backend_url' => l10n.invalidBackendUrl,
      'connection_failed' => l10n.connectionFailed,
      'invalid_response' => l10n.invalidResponse,
      'service_unavailable' => l10n.serviceUnavailable,
      'timeout' => l10n.requestTimedOut,
      'device_pairing_required' => l10n.devicePairingRequired,
      'device_credential_rejected' => l10n.deviceCredentialRevoked,
      'provider_not_configured' => l10n.providerNotConfigured,
      'cloud_consent_required' => l10n.providerConsentRequired,
      'provider_spending_limit' => l10n.providerSpendingLimit,
      'provider_rate_limited' => l10n.providerRateLimited,
      'provider_unavailable' => l10n.providerUnavailable,
      'provider_privacy_failure' => l10n.providerPrivacyFailure,
      'provider_invalid_response' => l10n.providerInvalidResponse,
      'too_many_requests' => l10n.tooManyPairingAttempts,
      _ => l10n.requestFailed,
    };
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.voiceCoordinator,
      builder: (context, _) {
        final l10n = AppLocalizations.of(context);
        final theme = Theme.of(context);
        final voiceBusy =
            widget.voiceCoordinator.isActiveFor(_voiceOwner) &&
            widget.voiceCoordinator.state != VoiceInteractionState.idle &&
            widget.voiceCoordinator.state != VoiceInteractionState.error;

        return NoryaPage(
          maxWidth: 820,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              NoryaHero(
                icon: Icons.auto_awesome_rounded,
                title: l10n.askAiTitle,
                description: l10n.askDescription,
              ),
              const SizedBox(height: AppTokens.space24),
              NoryaPanel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    TextField(
                      controller: _questionController,
                      textDirection:
                          widget.controller.locale.languageCode == 'ar'
                          ? TextDirection.rtl
                          : TextDirection.ltr,
                      minLines: 3,
                      maxLines: 6,
                      textInputAction: TextInputAction.done,
                      onSubmitted: _loading || voiceBusy
                          ? null
                          : (_) => _submit(),
                      decoration: InputDecoration(
                        labelText: l10n.questionLabel,
                        hintText: l10n.questionHint,
                        alignLabelWithHint: true,
                        prefixIcon: const Padding(
                          padding: EdgeInsets.only(bottom: 64),
                          child: Icon(Icons.question_answer_outlined),
                        ),
                      ),
                    ),
                    const SizedBox(height: AppTokens.space16),
                    VoiceQuestionControl(
                      coordinator: widget.voiceCoordinator,
                      owner: _voiceOwner,
                      enabled: !_loading && widget.controller.hasBackendAddress,
                      onStart: _startVoiceQuestion,
                    ),
                    const SizedBox(height: AppTokens.space16),
                    FilledButton.icon(
                      onPressed: _loading || voiceBusy ? null : () => _submit(),
                      icon: const Icon(Icons.auto_awesome_rounded),
                      label: Text(l10n.askButton),
                    ),
                  ],
                ),
              ),
              if (_loading) ...[
                const SizedBox(height: AppTokens.space24),
                Semantics(
                  liveRegion: true,
                  label: l10n.askingStatus,
                  child: NoryaPanel(
                    child: Row(
                      children: [
                        const SizedBox.square(
                          dimension: 28,
                          child: CircularProgressIndicator(strokeWidth: 3),
                        ),
                        const SizedBox(width: AppTokens.space16),
                        Expanded(
                          child: Text(
                            l10n.askingStatus,
                            style: theme.textTheme.bodyLarge,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
              if (_errorCode case final code?) ...[
                const SizedBox(height: AppTokens.space24),
                StatusBanner(
                  message: _localizedError(l10n, code),
                  kind: StatusBannerKind.error,
                ),
              ],
              if (_response case final response?) ...[
                const SizedBox(height: AppTokens.space24),
                _AnswerCard(response: response, announce: !_responseFromVoice),
              ],
            ],
          ),
        );
      },
    );
  }
}

class _AnswerCard extends StatelessWidget {
  const _AnswerCard({required this.response, required this.announce});

  final AskResponse response;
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
            const SizedBox(height: 24),
            Text(l10n.evidence, style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            if (response.evidence.isEmpty)
              Text(l10n.noEvidence)
            else
              ...response.evidence.map(
                (item) => ListTile(
                  contentPadding: const EdgeInsets.symmetric(vertical: 4),
                  leading: CircleAvatar(
                    backgroundColor: theme.colorScheme.secondaryContainer,
                    foregroundColor: theme.colorScheme.secondary,
                    child: const Icon(Icons.image_outlined),
                  ),
                  title: Text(
                    l10n.frameEvidence(
                      item.frameId,
                      item.similarity.toStringAsFixed(3),
                    ),
                  ),
                  subtitle: Text(item.timestamp),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
