import 'dart:async';

import 'package:flutter/widgets.dart' as flutter;
import 'package:flutter/services.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/security/device_auth_api.dart';
import '../../../core/security/device_auth_controller.dart';
import '../../../core/security/device_credential_store.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../l10n/generated/app_localizations.dart';

class DevicePairingScreen extends StatefulWidget {
  const DevicePairingScreen({
    required this.baseUrl,
    this.controller,
    this.credentialStore,
    super.key,
  });

  final String baseUrl;
  final DeviceAuthController? controller;
  final DeviceCredentialStore? credentialStore;

  @override
  State<DevicePairingScreen> createState() => _DevicePairingScreenState();
}

class _DevicePairingScreenState extends State<DevicePairingScreen> {
  late final DeviceAuthController _controller;
  late final bool _ownsController;
  final _pairingCodeController = TextEditingController();
  final _deviceNameController = TextEditingController(text: 'NORYA iPhone');

  @override
  void initState() {
    super.initState();
    _ownsController = widget.controller == null;
    _controller =
        widget.controller ??
        DeviceAuthController(
          store: widget.credentialStore ?? defaultDeviceCredentialStore,
          apiFactory: () => DeviceAuthApi(baseUrl: widget.baseUrl),
        );
    unawaited(_controller.initialize());
  }

  @override
  void dispose() {
    _pairingCodeController.dispose();
    _deviceNameController.dispose();
    if (_ownsController) _controller.dispose();
    super.dispose();
  }

  Future<void> _pair() async {
    FocusManager.instance.primaryFocus?.unfocus();
    final paired = await _controller.pair(
      pairingCode: _pairingCodeController.text,
      deviceName: _deviceNameController.text,
    );
    if (paired) _pairingCodeController.clear();
  }

  Future<void> _confirmUnpair() async {
    final l10n = AppLocalizations.of(context);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l10n.unpairDeviceTitle),
        content: Text(l10n.unpairDeviceConfirmation),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(l10n.cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(l10n.unpairDevice),
          ),
        ],
      ),
    );
    if (confirmed == true) await _controller.unpair();
  }

  String _statusMessage(AppLocalizations l10n) {
    return switch (_controller.state) {
      DeviceAuthState.loading => l10n.devicePairingChecking,
      DeviceAuthState.unpaired => l10n.deviceNotPaired,
      DeviceAuthState.paired => l10n.devicePaired,
      DeviceAuthState.expired => l10n.deviceCredentialExpired,
      DeviceAuthState.revoked => l10n.deviceCredentialRevoked,
      DeviceAuthState.error => _errorMessage(l10n),
    };
  }

  String _errorMessage(AppLocalizations l10n) {
    return switch (_controller.errorCode) {
      'pairing_code_invalid' => l10n.pairingCodeInvalid,
      'device_name_invalid' => l10n.deviceNameInvalid,
      'device_credential_rejected' => l10n.deviceCredentialRevoked,
      'keychain_unavailable' ||
      'keychain_read_failed' ||
      'keychain_write_failed' ||
      'keychain_delete_failed' ||
      'keychain_data_invalid' => l10n.deviceCredentialStorageFailed,
      'too_many_requests' => l10n.tooManyPairingAttempts,
      'timeout' => l10n.requestTimedOut,
      'invalid_backend_url' => l10n.invalidBackendUrl,
      'service_unavailable' => l10n.devicePairingUnavailable,
      'connection_failed' ||
      'dns_resolution_failed' ||
      'network_route_failed' ||
      'tls_validation_failed' => l10n.connectionFailed,
      _ => l10n.devicePairingFailed,
    };
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.deviceSecurity)),
      body: AuroraBackground(
        child: ListenableBuilder(
          listenable: _controller,
          builder: (context, _) => NoryaPage(
            maxWidth: 640,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                NoryaSectionHeader(
                  title: l10n.pairThisDevice,
                  description: l10n.devicePairingDescription,
                  trailing: Icon(
                    Icons.phonelink_lock_rounded,
                    color: theme.colorScheme.primary,
                    size: 40,
                  ),
                ),
                const SizedBox(height: AppTokens.space20),
                StatusBanner(
                  message: _statusMessage(l10n),
                  kind: _controller.state == DeviceAuthState.paired
                      ? StatusBannerKind.success
                      : _controller.state == DeviceAuthState.loading ||
                            _controller.state == DeviceAuthState.unpaired
                      ? StatusBannerKind.info
                      : StatusBannerKind.error,
                ),
                if (_controller.credential case final credential?) ...[
                  const SizedBox(height: 16),
                  Semantics(
                    label: l10n.pairedDeviceDetails(
                      credential.deviceName,
                      _formatDate(credential.expiresAt),
                    ),
                    child: NoryaPanel(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            credential.deviceName,
                            style: theme.textTheme.titleMedium,
                          ),
                          const SizedBox(height: 6),
                          Text(
                            l10n.deviceCredentialExpires(
                              _formatDate(credential.expiresAt),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
                if (_controller.state != DeviceAuthState.paired) ...[
                  const SizedBox(height: 24),
                  TextField(
                    key: const Key('devicePairingCodeField'),
                    controller: _pairingCodeController,
                    enabled: !_controller.busy,
                    keyboardType: TextInputType.number,
                    textInputAction: TextInputAction.next,
                    autofillHints: const [AutofillHints.oneTimeCode],
                    inputFormatters: [
                      FilteringTextInputFormatter.digitsOnly,
                      LengthLimitingTextInputFormatter(8),
                    ],
                    maxLength: 8,
                    textDirection: flutter.TextDirection.ltr,
                    decoration: InputDecoration(
                      labelText: l10n.eightDigitPairingCode,
                      helperText: l10n.pairingCodeHelp,
                      helperMaxLines: 3,
                      prefixIcon: const Icon(Icons.password_outlined),
                    ),
                    onSubmitted: (_) => FocusScope.of(context).nextFocus(),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('deviceNameField'),
                    controller: _deviceNameController,
                    enabled: !_controller.busy,
                    maxLength: 80,
                    textInputAction: TextInputAction.done,
                    decoration: InputDecoration(
                      labelText: l10n.deviceName,
                      prefixIcon: const Icon(Icons.phone_iphone),
                    ),
                    onSubmitted: (_) => _pair(),
                  ),
                  const SizedBox(height: 16),
                  FilledButton.icon(
                    key: const Key('pairDeviceButton'),
                    onPressed: _controller.busy ? null : _pair,
                    icon: _controller.busy
                        ? const SizedBox.square(
                            dimension: 20,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.link),
                    label: Text(
                      _controller.busy ? l10n.pairingDevice : l10n.pairDevice,
                    ),
                  ),
                ] else ...[
                  const SizedBox(height: 20),
                  OutlinedButton.icon(
                    key: const Key('unpairDeviceButton'),
                    onPressed: _controller.busy ? null : _confirmUnpair,
                    icon: const Icon(Icons.link_off),
                    label: Text(l10n.unpairDevice),
                  ),
                ],
                const SizedBox(height: 24),
                Text(
                  l10n.devicePairingAdminSeparation,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  String _formatDate(DateTime value) {
    final locale = Localizations.localeOf(context).toLanguageTag();
    return DateFormat.yMMMd(locale).add_jm().format(value.toLocal());
  }
}
