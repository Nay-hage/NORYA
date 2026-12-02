abstract final class AppConfig {
  static const defaultApiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: '',
  );

  static const supportedLanguageCodes = <String>['en', 'fr', 'ar'];
}
