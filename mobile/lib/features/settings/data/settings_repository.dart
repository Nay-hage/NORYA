import 'package:shared_preferences/shared_preferences.dart';

class SettingsRepository {
  SettingsRepository(this._preferences);

  static const _backendAddressKey = 'backend_address';
  static const _languageCodeKey = 'language_code';
  static const _proactiveObservationsKey = 'proactive_observations_enabled';
  static const _highContrastKey = 'high_contrast_enabled';
  static const _automaticHandsFreeListeningKey =
      'automatic_hands_free_listening_enabled';

  final SharedPreferences _preferences;

  String? loadBackendAddress() => _preferences.getString(_backendAddressKey);

  String? loadLanguageCode() => _preferences.getString(_languageCodeKey);

  bool loadProactiveObservationsEnabled() =>
      _preferences.getBool(_proactiveObservationsKey) ?? false;

  bool loadHighContrastEnabled() =>
      _preferences.getBool(_highContrastKey) ?? false;

  bool loadAutomaticHandsFreeListeningEnabled() =>
      _preferences.getBool(_automaticHandsFreeListeningKey) ?? false;

  Future<void> saveBackendAddress(String value) =>
      _preferences.setString(_backendAddressKey, value);

  Future<void> saveLanguageCode(String value) =>
      _preferences.setString(_languageCodeKey, value);

  Future<void> saveProactiveObservationsEnabled(bool value) =>
      _preferences.setBool(_proactiveObservationsKey, value);

  Future<void> saveHighContrastEnabled(bool value) =>
      _preferences.setBool(_highContrastKey, value);

  Future<void> saveAutomaticHandsFreeListeningEnabled(bool value) =>
      _preferences.setBool(_automaticHandsFreeListeningKey, value);
}
