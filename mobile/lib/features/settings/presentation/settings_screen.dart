import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../../app/app_controller.dart';
import '../../../core/api/fast_api_client.dart';
import '../../../core/api/privacy_models.dart';
import '../../../core/api/vision_provider_models.dart';
import '../../../core/platform/app_version.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/voice/voice_adapters.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../l10n/generated/app_localizations.dart';
import 'device_pairing_screen.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({
    required this.controller,
    this.speechSynthesizer,
    this.clientFactory,
    super.key,
  });

  final AppController controller;
  final SpeechSynthesizerAdapter? speechSynthesizer;
  final FastApiClient Function(String baseUrl)? clientFactory;

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  static const _cloudProcessingDisclosureV1 =
      'When OpenAI is explicitly selected, NORYA sends only the selected visual '
      'evidence, the question, capture times, and bounded advisory metadata to '
      "OpenAI for external processing. OpenAI's applicable API retention and "
      'abuse-monitoring policies apply. Local Qwen remains available separately. '
      'Consent can be withdrawn at any time and no cloud fallback is automatic.';

  late final TextEditingController _backendController;
  late final TextEditingController _privacyKeyController;
  bool _testing = false;
  String? _connectionMessage;
  String? _connectionDiagnosticCode;
  bool _connectionSucceeded = false;
  AppVersionInfo? _appVersion;
  bool _privacyBusy = false;
  PrivacyPreferences? _privacyPreferences;
  bool _visualMemoryConsent = false;
  bool _faceBlurringEnabled = true;
  int? _retentionDays;
  String? _privacyMessage;
  bool _privacySucceeded = false;
  bool _providerBusy = false;
  VisionProviderSettings? _providerSettings;
  String? _providerMessage;
  bool _providerSucceeded = false;
  bool _voiceDiagnosticsBusy = false;
  SpeechVoiceDiagnostics? _voiceDiagnostics;
  String? _voiceDiagnosticsError;

  @override
  void initState() {
    super.initState();
    _backendController = TextEditingController(
      text: widget.controller.backendAddress,
    );
    _privacyKeyController = TextEditingController();
    unawaited(_loadAppVersion());
    unawaited(_loadVoiceDiagnostics());
  }

  @override
  void dispose() {
    _backendController.dispose();
    _privacyKeyController.dispose();
    super.dispose();
  }

  String _privacyError(AppLocalizations l10n, ApiException error) {
    return switch (error.code) {
      'timeout' => l10n.requestTimedOut,
      'invalid_response' => l10n.invalidResponse,
      'http_503' || 'service_unavailable' => l10n.privacyAdministrationDisabled,
      'device_pairing_required' => l10n.devicePairingRequired,
      'device_credential_rejected' => l10n.deviceCredentialRevoked,
      _ => l10n.connectionFailed,
    };
  }

  String _providerError(AppLocalizations l10n, ApiException error) {
    return switch (error.code) {
      'administrator_authorization_required' =>
        l10n.providerAdministratorRequired,
      'administrator_authorization_rejected' =>
        l10n.providerAuthorizationRejected,
      'provider_not_configured' => l10n.providerNotConfigured,
      'cloud_consent_required' => l10n.providerConsentRequired,
      'provider_spending_limit' => l10n.providerSpendingLimit,
      'provider_rate_limited' => l10n.providerRateLimited,
      'provider_unavailable' => l10n.providerUnavailable,
      'provider_privacy_failure' => l10n.providerPrivacyFailure,
      'provider_invalid_response' => l10n.providerInvalidResponse,
      'timeout' => l10n.requestTimedOut,
      'invalid_response' => l10n.invalidResponse,
      'service_unavailable' => l10n.providerUnavailable,
      _ => l10n.connectionFailed,
    };
  }

  String _localizedCloudDisclosure(
    AppLocalizations l10n,
    VisionProviderSettings settings,
  ) {
    return settings.cloudProcessingDisclosure == _cloudProcessingDisclosureV1
        ? l10n.cloudProcessingDisclosureV1
        : settings.cloudProcessingDisclosure;
  }

  FastApiClient _createClient() =>
      widget.clientFactory?.call(widget.controller.backendAddress) ??
      FastApiClient(baseUrl: widget.controller.backendAddress);

  String? _administratorToken(AppLocalizations l10n) {
    final token = _privacyKeyController.text.trim();
    if (token.isNotEmpty) return token;
    setState(() {
      _providerSucceeded = false;
      _providerMessage = l10n.providerAdministratorRequired;
    });
    return null;
  }

  String _connectionError(AppLocalizations l10n, ApiException error) {
    return switch (error.code) {
      'dns_resolution_failed' => l10n.dnsResolutionFailed,
      'network_route_failed' => l10n.networkRoutingFailed,
      'tls_validation_failed' => l10n.tlsValidationFailed,
      'timeout' => l10n.requestTimedOut,
      'invalid_backend_url' => l10n.invalidBackendUrl,
      'invalid_response' => l10n.invalidResponse,
      _ => l10n.connectionFailed,
    };
  }

  Future<void> _loadAppVersion() async {
    final value = await AppVersionService().load();
    if (mounted) setState(() => _appVersion = value);
  }

  Future<void> _loadVoiceDiagnostics() async {
    final synthesizer = widget.speechSynthesizer;
    if (synthesizer is! SpeechSynthesizerDiagnosticsAdapter) return;
    final diagnosticsAdapter =
        synthesizer as SpeechSynthesizerDiagnosticsAdapter;
    if (mounted) {
      setState(() {
        _voiceDiagnosticsBusy = true;
        _voiceDiagnosticsError = null;
      });
    }
    try {
      final diagnostics = await diagnosticsAdapter.diagnostics();
      if (!mounted) return;
      setState(() => _voiceDiagnostics = diagnostics);
    } on VoiceAdapterException catch (error) {
      if (!mounted) return;
      setState(() => _voiceDiagnosticsError = error.code);
    } finally {
      if (mounted) setState(() => _voiceDiagnosticsBusy = false);
    }
  }

  String _voiceQualityLabel(
    AppLocalizations l10n,
    SpeechVoiceQuality quality,
  ) => switch (quality) {
    SpeechVoiceQuality.premium => l10n.voiceQualityPremium,
    SpeechVoiceQuality.enhanced => l10n.voiceQualityEnhanced,
    SpeechVoiceQuality.standard => l10n.voiceQualityStandard,
  };

  String _voiceDescription(AppLocalizations l10n, SpeechVoice voice) =>
      '${voice.name} · ${voice.language} · '
      '${_voiceQualityLabel(l10n, voice.quality)}\n${voice.identifier}';

  Future<void> _loadPrivacy() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _privacyBusy = true;
      _privacyMessage = null;
    });
    FastApiClient? client;
    try {
      client = _createClient();
      final preferences = await client.getPrivacyPreferences();
      if (!mounted) return;
      setState(() {
        _privacyPreferences = preferences;
        _visualMemoryConsent = preferences.visualMemoryConsent;
        _faceBlurringEnabled = preferences.faceBlurringEnabled;
        _retentionDays = preferences.retentionDays;
        _privacySucceeded = true;
        _privacyMessage = preferences.administrationEnabled
            ? l10n.privacySettingsLoaded
            : l10n.privacyAdministrationDisabled;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _privacySucceeded = false;
        _privacyMessage = _privacyError(l10n, error);
      });
    } finally {
      client?.close();
      if (mounted) setState(() => _privacyBusy = false);
    }
  }

  Future<void> _savePrivacy() async {
    final l10n = AppLocalizations.of(context);
    final key = _privacyKeyController.text.trim();
    if (key.isEmpty) {
      setState(() {
        _privacySucceeded = false;
        _privacyMessage = l10n.privacyAccessKeyHelp;
      });
      return;
    }
    setState(() {
      _privacyBusy = true;
      _privacyMessage = null;
    });
    FastApiClient? client;
    try {
      client = _createClient();
      final preferences = await client.updatePrivacyPreferences(
        administratorToken: key,
        visualMemoryConsent: _visualMemoryConsent,
        faceBlurringEnabled: _faceBlurringEnabled,
        retentionDays: _retentionDays,
      );
      if (!mounted) return;
      setState(() {
        _privacyPreferences = preferences;
        _visualMemoryConsent = preferences.visualMemoryConsent;
        _faceBlurringEnabled = preferences.faceBlurringEnabled;
        _retentionDays = preferences.retentionDays;
        _privacySucceeded = true;
        _privacyMessage = l10n.privacySettingsSaved;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _privacySucceeded = false;
        _privacyMessage = _privacyError(l10n, error);
      });
    } finally {
      client?.close();
      if (mounted) setState(() => _privacyBusy = false);
    }
  }

  Future<void> _loadProviderSettings() async {
    final l10n = AppLocalizations.of(context);
    final token = _administratorToken(l10n);
    if (token == null) return;
    setState(() {
      _providerBusy = true;
      _providerMessage = null;
    });
    FastApiClient? client;
    try {
      client = _createClient();
      final settings = await client.getVisionProviderSettings(
        administratorToken: token,
      );
      if (!mounted) return;
      setState(() {
        _providerSettings = settings;
        _providerSucceeded = true;
        _providerMessage = l10n.providerSettingsLoaded;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _providerSucceeded = false;
        _providerMessage = _providerError(l10n, error);
      });
    } finally {
      client?.close();
      if (mounted) setState(() => _providerBusy = false);
    }
  }

  Future<void> _updateProvider({
    required VisionProvider provider,
    required bool cloudConsent,
  }) async {
    final l10n = AppLocalizations.of(context);
    final token = _administratorToken(l10n);
    if (token == null) return;
    setState(() {
      _providerBusy = true;
      _providerMessage = null;
    });
    FastApiClient? client;
    try {
      client = _createClient();
      final settings = await client.updateVisionProviderSettings(
        administratorToken: token,
        provider: provider,
        cloudVisionConsent: cloudConsent,
      );
      if (!mounted) return;
      setState(() {
        _providerSettings = settings;
        _providerSucceeded = true;
        _providerMessage = provider == VisionProvider.ollama
            ? l10n.localProviderActivated
            : l10n.cloudProviderActivated;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _providerSucceeded = false;
        _providerMessage = _providerError(l10n, error);
      });
    } finally {
      client?.close();
      if (mounted) setState(() => _providerBusy = false);
    }
  }

  Future<void> _activateOpenAi() async {
    final settings = _providerSettings;
    if (settings == null) return;
    final l10n = AppLocalizations.of(context);
    if (!settings.openAiConfigured) {
      setState(() {
        _providerSucceeded = false;
        _providerMessage = l10n.providerNotConfigured;
      });
      return;
    }
    var accepted = false;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          semanticLabel: l10n.cloudConsentTitle,
          title: Text(l10n.cloudConsentTitle),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(l10n.cloudConsentExplanation),
                const SizedBox(height: 12),
                Semantics(
                  label: _localizedCloudDisclosure(l10n, settings),
                  child: Text(_localizedCloudDisclosure(l10n, settings)),
                ),
                const SizedBox(height: 12),
                CheckboxListTile(
                  key: const Key('cloudConsentCheckbox'),
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  value: accepted,
                  title: Text(l10n.cloudConsentAcknowledgement),
                  onChanged: (value) {
                    setDialogState(() => accepted = value ?? false);
                  },
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(false),
              child: Text(l10n.cancel),
            ),
            FilledButton(
              key: const Key('confirmCloudProviderButton'),
              onPressed: accepted
                  ? () => Navigator.of(dialogContext).pop(true)
                  : null,
              child: Text(l10n.activateCloudProvider),
            ),
          ],
        ),
      ),
    );
    if (confirmed == true && mounted) {
      await _updateProvider(
        provider: VisionProvider.openai,
        cloudConsent: true,
      );
    }
  }

  String _formatUsd(int microusd) =>
      '\$${(microusd / 1000000).toStringAsFixed(2)} USD';

  Future<void> _save() async {
    await widget.controller.setBackendAddress(_backendController.text);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(AppLocalizations.of(context).settingsSaved)),
    );
  }

  Future<void> _testConnection() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _testing = true;
      _connectionMessage = null;
      _connectionDiagnosticCode = null;
    });

    FastApiClient? client;
    try {
      client = FastApiClient(baseUrl: _backendController.text);
      await client.getRoot();
      if (!mounted) return;
      setState(() {
        _connectionSucceeded = true;
        _connectionMessage = l10n.connected;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _connectionSucceeded = false;
        _connectionMessage = _connectionError(l10n, error);
        _connectionDiagnosticCode = error.diagnosticCode;
      });
    } finally {
      client?.close();
      if (mounted) setState(() => _testing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    return NoryaPage(
      maxWidth: AppTokens.readingWidth,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          NoryaHero(
            icon: Icons.tune_rounded,
            title: l10n.settingsTitle,
            description: l10n.accessibilityDescription,
          ),
          const SizedBox(height: AppTokens.space24),
          NoryaSettingsGroup(
            icon: Icons.language_rounded,
            title: l10n.appearanceAndLanguage,
            description: l10n.appearanceAndLanguageDescription,
            children: [
              Text(l10n.language, style: theme.textTheme.titleMedium),
              const SizedBox(height: AppTokens.space12),
              SegmentedButton<String>(
                direction: MediaQuery.textScalerOf(context).scale(1) >= 1.5
                    ? Axis.vertical
                    : Axis.horizontal,
                segments: [
                  ButtonSegment(value: 'en', label: Text(l10n.english)),
                  ButtonSegment(value: 'fr', label: Text(l10n.french)),
                  ButtonSegment(value: 'ar', label: Text(l10n.arabic)),
                ],
                selected: {widget.controller.locale.languageCode},
                onSelectionChanged: (selection) {
                  widget.controller.setLocale(Locale(selection.first));
                },
                showSelectedIcon: true,
              ),
              const SizedBox(height: AppTokens.space16),
              const Divider(),
              SwitchListTile.adaptive(
                key: const Key('highContrastToggle'),
                contentPadding: EdgeInsets.zero,
                secondary: const Icon(Icons.contrast_rounded),
                title: Text(l10n.highContrast),
                subtitle: Text(l10n.highContrastHelp),
                value: widget.controller.highContrastEnabled,
                onChanged: widget.controller.setHighContrastEnabled,
              ),
            ],
          ),
          const SizedBox(height: AppTokens.space24),
          NoryaSectionHeader(
            title: l10n.connectionSettings,
            description: l10n.connectionSettingsDescription,
          ),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(l10n.backendAddress, style: theme.textTheme.titleMedium),
                const SizedBox(height: 12),
                TextField(
                  controller: _backendController,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  textDirection: TextDirection.ltr,
                  decoration: InputDecoration(
                    hintText: l10n.backendAddressHint,
                    prefixIcon: const Icon(Icons.dns_outlined),
                    helperText: l10n.backendAddressHelp,
                    helperMaxLines: 3,
                  ),
                ),
                const SizedBox(height: 16),
                Wrap(
                  spacing: 12,
                  runSpacing: 12,
                  children: [
                    FilledButton.icon(
                      onPressed: _save,
                      icon: const Icon(Icons.save_outlined),
                      label: Text(l10n.saveSettings),
                    ),
                    OutlinedButton.icon(
                      onPressed: _testing ? null : _testConnection,
                      icon: _testing
                          ? const SizedBox.square(
                              dimension: 20,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.wifi_tethering),
                      label: Text(
                        _testing ? l10n.testingConnection : l10n.testConnection,
                      ),
                    ),
                  ],
                ),
                if (_connectionMessage case final message?) ...[
                  const SizedBox(height: 20),
                  StatusBanner(
                    message: message,
                    kind: _connectionSucceeded
                        ? StatusBannerKind.success
                        : StatusBannerKind.error,
                  ),
                  if (_connectionDiagnosticCode case final diagnostic?) ...[
                    const SizedBox(height: 8),
                    Semantics(
                      label: l10n.connectionDiagnosticCode(diagnostic),
                      child: SelectionArea(
                        child: Text(
                          l10n.connectionDiagnosticCode(diagnostic),
                          style: theme.textTheme.bodySmall,
                        ),
                      ),
                    ),
                  ],
                ],
              ],
            ),
          ),
          NoryaSectionHeader(
            title: l10n.securityAndPrivacy,
            description: l10n.securityAndPrivacyDescription,
          ),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.phonelink_lock_outlined,
                      color: theme.colorScheme.primary,
                      size: 32,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        l10n.deviceSecurity,
                        style: theme.textTheme.titleLarge,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(l10n.deviceSecuritySettingsHelp),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  key: const Key('openDevicePairingButton'),
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (context) => DevicePairingScreen(
                        baseUrl: widget.controller.backendAddress,
                      ),
                    ),
                  ),
                  icon: const Icon(Icons.security_outlined),
                  label: Text(l10n.manageDevicePairing),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppTokens.space24),
          NoryaSectionHeader(
            title: l10n.voiceAndObservations,
            description: l10n.voiceAndObservationsDescription,
          ),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile.adaptive(
                  key: const Key('automaticHandsFreeListeningToggle'),
                  contentPadding: EdgeInsets.zero,
                  secondary: const Icon(Icons.hearing_outlined),
                  title: Text(l10n.automaticHandsFreeListening),
                  subtitle: Text(l10n.automaticHandsFreeListeningHelp),
                  value: widget.controller.automaticHandsFreeListeningEnabled,
                  onChanged:
                      widget.controller.setAutomaticHandsFreeListeningEnabled,
                ),
                const Divider(height: 24),
                SwitchListTile.adaptive(
                  key: const Key('proactiveObservationsToggle'),
                  contentPadding: EdgeInsets.zero,
                  secondary: const Icon(Icons.record_voice_over_outlined),
                  title: Text(l10n.proactiveObservations),
                  subtitle: Text(l10n.proactiveObservationsHelp),
                  value: widget.controller.proactiveObservationsEnabled,
                  onChanged: widget.controller.setProactiveObservationsEnabled,
                ),
                const SizedBox(height: 8),
                Semantics(
                  label: l10n.proactiveObservationsDisclaimer,
                  child: Text(
                    l10n.proactiveObservationsDisclaimer,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: theme.colorScheme.onSurfaceVariant,
                      height: 1.4,
                    ),
                  ),
                ),
                if (widget.speechSynthesizer
                    is SpeechSynthesizerDiagnosticsAdapter) ...[
                  const Divider(height: 32),
                  ExpansionTile(
                    key: const Key('voiceDiagnosticsTile'),
                    tilePadding: EdgeInsets.zero,
                    childrenPadding: const EdgeInsets.only(bottom: 8),
                    leading: const Icon(Icons.graphic_eq_outlined),
                    title: Text(l10n.voiceDiagnostics),
                    subtitle: Text(l10n.voiceDiagnosticsDescription),
                    children: [
                      if (_voiceDiagnosticsBusy)
                        const Padding(
                          padding: EdgeInsets.all(12),
                          child: Center(child: CircularProgressIndicator()),
                        )
                      else if (_voiceDiagnosticsError != null)
                        Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: Text(l10n.voiceDiagnosticsUnavailable),
                        )
                      else ...[
                        Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: Text(
                            l10n.selectedSynthesisVoice,
                            style: theme.textTheme.titleSmall,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: SelectableText(
                            _voiceDiagnostics?.selectedVoice == null
                                ? l10n.voiceNotSelectedYet
                                : _voiceDescription(
                                    l10n,
                                    _voiceDiagnostics!.selectedVoice!,
                                  ),
                          ),
                        ),
                        const SizedBox(height: 16),
                        Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: Text(
                            l10n.availableArabicVoices,
                            style: theme.textTheme.titleSmall,
                          ),
                        ),
                        const SizedBox(height: 6),
                        if (_voiceDiagnostics?.arabicVoices.isEmpty ?? true)
                          Align(
                            alignment: AlignmentDirectional.centerStart,
                            child: Text(l10n.speechVoiceUnavailable),
                          )
                        else
                          for (final voice
                              in _voiceDiagnostics!.arabicVoices) ...[
                            Align(
                              alignment: AlignmentDirectional.centerStart,
                              child: SelectableText(
                                _voiceDescription(l10n, voice),
                              ),
                            ),
                            const SizedBox(height: 10),
                          ],
                      ],
                      const SizedBox(height: 8),
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: OutlinedButton.icon(
                          key: const Key('refreshVoiceDiagnosticsButton'),
                          onPressed: _voiceDiagnosticsBusy
                              ? null
                              : _loadVoiceDiagnostics,
                          icon: const Icon(Icons.refresh),
                          label: Text(l10n.refreshVoiceDiagnostics),
                        ),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppTokens.space24),
          NoryaSectionHeader(title: l10n.privacyAndData),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.privacy_tip_outlined,
                      color: theme.colorScheme.primary,
                      size: 32,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        l10n.privacyAndData,
                        style: theme.textTheme.titleLarge,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  l10n.privacyExplanation,
                  style: theme.textTheme.bodyLarge?.copyWith(height: 1.45),
                ),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  onPressed: _privacyBusy ? null : _loadPrivacy,
                  icon: const Icon(Icons.refresh),
                  label: Text(l10n.loadPrivacySettings),
                ),
                if (_privacyPreferences != null) ...[
                  const SizedBox(height: 16),
                  SwitchListTile.adaptive(
                    contentPadding: EdgeInsets.zero,
                    title: Text(l10n.visualMemoryConsent),
                    subtitle: Text(l10n.visualMemoryConsentHelp),
                    value: _visualMemoryConsent,
                    onChanged: _privacyBusy
                        ? null
                        : (value) =>
                              setState(() => _visualMemoryConsent = value),
                  ),
                  const SizedBox(height: 12),
                  SwitchListTile.adaptive(
                    contentPadding: EdgeInsets.zero,
                    title: Text(l10n.faceBlurring),
                    subtitle: Text(l10n.faceBlurringHelp),
                    value: _faceBlurringEnabled,
                    onChanged: _privacyBusy
                        ? null
                        : (value) =>
                              setState(() => _faceBlurringEnabled = value),
                  ),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<int?>(
                    isExpanded: true,
                    initialValue: _retentionDays,
                    decoration: InputDecoration(labelText: l10n.retention),
                    items: [
                      DropdownMenuItem<int?>(
                        value: null,
                        child: Text(l10n.keepUntilDeleted),
                      ),
                      for (final days in const [7, 30, 90])
                        DropdownMenuItem<int?>(
                          value: days,
                          child: Text(l10n.retentionDays(days)),
                        ),
                    ],
                    onChanged: _privacyBusy
                        ? null
                        : (value) => setState(() => _retentionDays = value),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    l10n.retentionAutomaticDeletionHelp,
                    style: theme.textTheme.bodySmall,
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _privacyKeyController,
                    obscureText: true,
                    autocorrect: false,
                    enableSuggestions: false,
                    decoration: InputDecoration(
                      labelText: l10n.privacyAccessKey,
                      helperText: l10n.privacyAccessKeyHelp,
                      helperMaxLines: 3,
                    ),
                  ),
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed:
                        _privacyBusy ||
                            !(_privacyPreferences?.administrationEnabled ??
                                false)
                        ? null
                        : _savePrivacy,
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        if (_privacyBusy)
                          const SizedBox.square(
                            dimension: 20,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        else
                          const Icon(Icons.verified_user_outlined),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(
                            l10n.savePrivacySettings,
                            textAlign: TextAlign.center,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                Text(l10n.manageBackupsOnDashboard),
                if (_privacyMessage case final message?) ...[
                  const SizedBox(height: 12),
                  StatusBanner(
                    message: message,
                    kind: _privacySucceeded
                        ? StatusBannerKind.success
                        : StatusBannerKind.error,
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.auto_awesome_outlined,
                      color: theme.colorScheme.primary,
                      size: 32,
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        l10n.visualAiProvider,
                        style: theme.textTheme.titleLarge,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Text(
                  l10n.visualAiProviderDescription,
                  style: theme.textTheme.bodyLarge?.copyWith(height: 1.45),
                ),
                const SizedBox(height: 16),
                OutlinedButton.icon(
                  key: const Key('loadProviderSettingsButton'),
                  onPressed: _providerBusy || _privacyPreferences == null
                      ? null
                      : _loadProviderSettings,
                  icon: _providerBusy
                      ? const SizedBox.square(
                          dimension: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.refresh),
                  label: Text(l10n.loadProviderSettings),
                ),
                if (_providerSettings case final settings?) ...[
                  const SizedBox(height: 16),
                  Semantics(
                    container: true,
                    liveRegion: true,
                    label:
                        '${l10n.currentProvider}: '
                        '${settings.provider == VisionProvider.ollama ? l10n.localAiName : l10n.cloudAiName}. '
                        '${settings.cloudVisionConsent ? l10n.cloudConsentEnabled : l10n.cloudConsentDisabled}',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _ProviderStatusBadge(
                          icon: Icons.check_circle,
                          label: settings.provider == VisionProvider.ollama
                              ? l10n.localAiName
                              : l10n.cloudAiName,
                        ),
                        const SizedBox(height: 8),
                        _ProviderStatusBadge(
                          icon: settings.cloudVisionConsent
                              ? Icons.cloud_done_outlined
                              : Icons.cloud_off_outlined,
                          label: settings.cloudVisionConsent
                              ? l10n.cloudConsentEnabled
                              : l10n.cloudConsentDisabled,
                        ),
                        const SizedBox(height: 8),
                        _ProviderStatusBadge(
                          icon: settings.openAiConfigured
                              ? Icons.settings_outlined
                              : Icons.warning_amber_rounded,
                          label: settings.openAiConfigured
                              ? l10n.openAiConfigured
                              : l10n.openAiNotConfigured,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  _ProviderOption(
                    key: const Key('localProviderOption'),
                    icon: Icons.computer_rounded,
                    title: l10n.localAiName,
                    description: l10n.localAiDescription,
                    selected: settings.provider == VisionProvider.ollama,
                    enabled: !_providerBusy,
                    selectedLabel: l10n.providerSelected,
                    onTap: () => _updateProvider(
                      provider: VisionProvider.ollama,
                      cloudConsent: false,
                    ),
                  ),
                  const SizedBox(height: 12),
                  _ProviderOption(
                    key: const Key('cloudProviderOption'),
                    icon: Icons.cloud_outlined,
                    title: l10n.cloudAiName,
                    description: l10n.cloudAiDescription,
                    selected: settings.provider == VisionProvider.openai,
                    enabled: !_providerBusy && settings.openAiConfigured,
                    selectedLabel: l10n.providerSelected,
                    onTap: _activateOpenAi,
                  ),
                  if (!settings.openAiConfigured) ...[
                    const SizedBox(height: 8),
                    Text(
                      l10n.providerNotConfigured,
                      style: theme.textTheme.bodyMedium?.copyWith(
                        color: theme.colorScheme.error,
                      ),
                    ),
                  ],
                  const SizedBox(height: 8),
                  ExpansionTile(
                    key: const Key('providerTechnicalDetails'),
                    tilePadding: EdgeInsets.zero,
                    childrenPadding: const EdgeInsets.only(bottom: 8),
                    title: Text(l10n.providerTechnicalDetails),
                    children: [
                      Align(
                        alignment: AlignmentDirectional.centerStart,
                        child: Text(
                          [
                            l10n.providerModel(settings.openAiModel),
                            l10n.providerImagesPerRequest(
                              settings.cloudMaxImages,
                            ),
                            l10n.providerDailyRequests(
                              settings.cloudDailyRequestLimit,
                            ),
                            l10n.providerMonthlyRequests(
                              settings.cloudMonthlyRequestLimit,
                            ),
                            l10n.providerDailySpend(
                              _formatUsd(settings.cloudDailySpendLimitMicrousd),
                            ),
                            l10n.providerMonthlySpend(
                              _formatUsd(
                                settings.cloudMonthlySpendLimitMicrousd,
                              ),
                            ),
                          ].join('\n'),
                          style: theme.textTheme.bodyMedium?.copyWith(
                            height: 1.55,
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
                if (_providerMessage case final message?) ...[
                  const SizedBox(height: 12),
                  StatusBanner(
                    message: message,
                    kind: _providerSucceeded
                        ? StatusBannerKind.success
                        : StatusBannerKind.error,
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppTokens.space24),
          NoryaSectionHeader(
            title: l10n.aboutNorya,
            description: l10n.aboutNoryaDescription,
          ),
          const SizedBox(height: AppTokens.space12),
          NoryaPanel(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(
                  Icons.accessibility_new,
                  color: theme.colorScheme.primary,
                  size: 32,
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        l10n.accessibility,
                        style: theme.textTheme.titleLarge,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        l10n.accessibilityDescription,
                        style: theme.textTheme.bodyLarge?.copyWith(
                          height: 1.45,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          if (_appVersion case final version?) ...[
            const SizedBox(height: 20),
            Semantics(
              label: l10n.applicationVersion(
                version.version,
                version.buildNumber,
              ),
              child: Text(
                l10n.applicationVersion(version.version, version.buildNumber),
                textAlign: TextAlign.center,
                style: theme.textTheme.bodySmall,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _ProviderOption extends StatelessWidget {
  const _ProviderOption({
    required this.icon,
    required this.title,
    required this.description,
    required this.selected,
    required this.enabled,
    required this.selectedLabel,
    required this.onTap,
    super.key,
  });

  final IconData icon;
  final String title;
  final String description;
  final bool selected;
  final bool enabled;
  final String selectedLabel;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      button: true,
      selected: selected,
      enabled: enabled,
      label: '$title. $description${selected ? '. $selectedLabel' : ''}',
      child: Material(
        color: selected
            ? theme.colorScheme.primaryContainer
            : theme.colorScheme.surfaceContainerLow,
        shape: RoundedRectangleBorder(
          side: BorderSide(
            color: selected
                ? theme.colorScheme.primary
                : theme.colorScheme.outlineVariant,
            width: selected ? 2 : 1,
          ),
          borderRadius: BorderRadius.circular(AppTokens.radiusCard),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: enabled ? onTap : null,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 72),
            child: Padding(
              padding: const EdgeInsets.all(AppTokens.space16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(icon, color: theme.colorScheme.primary, size: 28),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(title, style: theme.textTheme.titleMedium),
                        const SizedBox(height: 4),
                        Text(description),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Icon(
                    selected
                        ? Icons.radio_button_checked
                        : Icons.radio_button_unchecked,
                    color: selected
                        ? theme.colorScheme.primary
                        : theme.colorScheme.outline,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ProviderStatusBadge extends StatelessWidget {
  const _ProviderStatusBadge({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: theme.colorScheme.secondaryContainer,
        borderRadius: BorderRadius.circular(AppTokens.radiusControl),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 20, color: theme.colorScheme.onSecondaryContainer),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                label,
                style: theme.textTheme.labelLarge?.copyWith(
                  color: theme.colorScheme.onSecondaryContainer,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
