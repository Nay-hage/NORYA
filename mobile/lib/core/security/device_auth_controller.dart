import 'package:flutter/foundation.dart';

import '../api/fast_api_client.dart';
import 'device_auth_api.dart';
import 'device_credential.dart';
import 'device_credential_store.dart';

enum DeviceAuthState { loading, unpaired, paired, expired, revoked, error }

class DeviceAuthController extends ChangeNotifier {
  factory DeviceAuthController({
    required DeviceCredentialStore store,
    required DeviceAuthApi Function() apiFactory,
    DateTime Function()? utcNow,
  }) => DeviceAuthController._(
    store,
    apiFactory,
    utcNow ?? (() => DateTime.now().toUtc()),
  );

  DeviceAuthController._(this._store, this._apiFactory, this._utcNow);

  final DeviceCredentialStore _store;
  final DeviceAuthApi Function() _apiFactory;
  final DateTime Function() _utcNow;

  DeviceAuthState _state = DeviceAuthState.loading;
  DeviceCredential? _credential;
  String? _errorCode;
  bool _busy = false;
  bool _disposed = false;

  DeviceAuthState get state => _state;
  DeviceCredential? get credential => _credential;
  String? get errorCode => _errorCode;
  bool get busy => _busy;

  Future<void> initialize() async {
    _setBusy(true);
    try {
      final credential = await _store.read();
      _credential = credential;
      _errorCode = null;
      if (credential == null) {
        _state = DeviceAuthState.unpaired;
      } else if (credential.isExpiredAt(_utcNow())) {
        _state = DeviceAuthState.expired;
      } else {
        await _verify(credential);
      }
    } on DeviceCredentialStorageException catch (error) {
      _state = DeviceAuthState.error;
      _errorCode = error.code;
    } finally {
      _setBusy(false);
    }
  }

  Future<bool> pair({
    required String pairingCode,
    required String deviceName,
  }) async {
    final normalizedCode = pairingCode.trim();
    final normalizedName = deviceName.trim();
    if (!RegExp(r'^\d{8}$').hasMatch(normalizedCode)) {
      _errorCode = 'pairing_code_invalid';
      _state = DeviceAuthState.error;
      _notify();
      return false;
    }
    if (normalizedName.isEmpty || normalizedName.length > 80) {
      _errorCode = 'device_name_invalid';
      _state = DeviceAuthState.error;
      _notify();
      return false;
    }

    _setBusy(true);
    final api = _apiFactory();
    try {
      final credential = await api.claimPairingCode(
        pairingCode: normalizedCode,
        deviceName: normalizedName,
      );
      await _store.write(credential);
      _credential = credential;
      _state = DeviceAuthState.paired;
      _errorCode = null;
      return true;
    } on ApiException catch (error) {
      _errorCode = error.code;
      _state = DeviceAuthState.error;
      return false;
    } on DeviceCredentialStorageException catch (error) {
      _errorCode = error.code;
      _state = DeviceAuthState.error;
      return false;
    } finally {
      api.close();
      _setBusy(false);
    }
  }

  Future<bool> unpair() async {
    _setBusy(true);
    try {
      await _store.delete();
      _credential = null;
      _state = DeviceAuthState.unpaired;
      _errorCode = null;
      return true;
    } on DeviceCredentialStorageException catch (error) {
      _state = DeviceAuthState.error;
      _errorCode = error.code;
      return false;
    } finally {
      _setBusy(false);
    }
  }

  Future<void> _verify(DeviceCredential credential) async {
    final api = _apiFactory();
    try {
      final identity = await api.currentDevice(credential.accessToken);
      if (identity.revokedAt != null) {
        await _store.delete();
        _credential = null;
        _state = DeviceAuthState.revoked;
      } else {
        _state = DeviceAuthState.paired;
      }
    } on ApiException catch (error) {
      if (error.code == 'device_credential_rejected') {
        await _store.delete();
        _credential = null;
        _state = DeviceAuthState.revoked;
        _errorCode = error.code;
      } else {
        _state = DeviceAuthState.error;
        _errorCode = error.code;
      }
    } on DeviceCredentialStorageException catch (error) {
      _state = DeviceAuthState.error;
      _errorCode = error.code;
    } finally {
      api.close();
    }
  }

  void _setBusy(bool value) {
    _busy = value;
    _notify();
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
