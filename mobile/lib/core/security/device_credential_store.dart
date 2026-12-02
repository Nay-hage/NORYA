import 'dart:convert';

import 'package:flutter/services.dart';

import 'device_credential.dart';

abstract interface class DeviceCredentialProvider {
  Future<String?> readValidAccessToken();

  Future<void> rejectCredential();
}

abstract interface class DeviceCredentialStore
    implements DeviceCredentialProvider {
  Future<DeviceCredential?> read();

  Future<void> write(DeviceCredential credential);

  Future<void> delete();
}

class DeviceCredentialProviderRegistry {
  DeviceCredentialProviderRegistry._();

  static DeviceCredentialProvider _current =
      const _NoDeviceCredentialProvider();

  static DeviceCredentialProvider get current => _current;

  static void configure(DeviceCredentialProvider provider) {
    _current = provider;
  }
}

class _NoDeviceCredentialProvider implements DeviceCredentialProvider {
  const _NoDeviceCredentialProvider();

  @override
  Future<String?> readValidAccessToken() async => null;

  @override
  Future<void> rejectCredential() async {}
}

class KeychainDeviceCredentialStore implements DeviceCredentialStore {
  factory KeychainDeviceCredentialStore({
    MethodChannel channel = const MethodChannel(
      'com.multimediaai.norya/device_credential',
    ),
    DateTime Function()? utcNow,
  }) => KeychainDeviceCredentialStore._(
    channel,
    utcNow ?? (() => DateTime.now().toUtc()),
  );

  KeychainDeviceCredentialStore._(this._channel, this._utcNow);

  final MethodChannel _channel;
  final DateTime Function() _utcNow;

  @override
  Future<DeviceCredential?> read() async {
    try {
      final payload = await _channel.invokeMethod<String>('read');
      if (payload == null) return null;
      final decoded = jsonDecode(payload);
      if (decoded is! Map<String, dynamic>) {
        throw const FormatException('Invalid device credential');
      }
      return DeviceCredential.fromJson(decoded);
    } on MissingPluginException catch (error) {
      throw DeviceCredentialStorageException('keychain_unavailable', error);
    } on PlatformException catch (error) {
      throw DeviceCredentialStorageException('keychain_read_failed', error);
    } on FormatException catch (error) {
      throw DeviceCredentialStorageException('keychain_data_invalid', error);
    } on TypeError catch (error) {
      throw DeviceCredentialStorageException('keychain_data_invalid', error);
    }
  }

  @override
  Future<void> write(DeviceCredential credential) async {
    try {
      await _channel.invokeMethod<void>('write', {
        'value': jsonEncode(credential.toJson()),
      });
    } on MissingPluginException catch (error) {
      throw DeviceCredentialStorageException('keychain_unavailable', error);
    } on PlatformException catch (error) {
      throw DeviceCredentialStorageException('keychain_write_failed', error);
    }
  }

  @override
  Future<void> delete() async {
    try {
      await _channel.invokeMethod<void>('delete');
    } on MissingPluginException catch (error) {
      throw DeviceCredentialStorageException('keychain_unavailable', error);
    } on PlatformException catch (error) {
      throw DeviceCredentialStorageException('keychain_delete_failed', error);
    }
  }

  @override
  Future<String?> readValidAccessToken() async {
    try {
      final credential = await read();
      if (credential == null || credential.isExpiredAt(_utcNow())) return null;
      return credential.accessToken;
    } on DeviceCredentialStorageException {
      return null;
    }
  }

  @override
  Future<void> rejectCredential() async {
    try {
      await delete();
    } on DeviceCredentialStorageException {
      // The protected request still fails closed even if local cleanup fails.
    }
  }
}

class DeviceCredentialStorageException implements Exception {
  const DeviceCredentialStorageException(this.code, [this.cause]);

  final String code;
  final Object? cause;
}

final DeviceCredentialStore defaultDeviceCredentialStore =
    KeychainDeviceCredentialStore();
