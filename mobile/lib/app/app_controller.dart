import 'package:flutter/widgets.dart';

import '../core/config/app_config.dart';
import '../features/history/data/history_repository.dart';
import '../features/history/domain/history_entry.dart';
import '../features/settings/data/settings_repository.dart';

class AppController extends ChangeNotifier {
  AppController(this._historyRepository, this._settingsRepository);

  final HistoryRepository _historyRepository;
  final SettingsRepository _settingsRepository;

  Locale _locale = const Locale('en');
  String _backendAddress = AppConfig.defaultApiBaseUrl;
  List<HistoryEntry> _history = const [];
  bool _proactiveObservationsEnabled = false;
  bool _highContrastEnabled = false;
  bool _automaticHandsFreeListeningEnabled = false;
  int _activeUserQuestions = 0;

  Locale get locale => _locale;
  String get backendAddress => _backendAddress;
  List<HistoryEntry> get history => List.unmodifiable(_history);
  bool get hasBackendAddress => _backendAddress.trim().isNotEmpty;
  bool get proactiveObservationsEnabled => _proactiveObservationsEnabled;
  bool get highContrastEnabled => _highContrastEnabled;
  bool get automaticHandsFreeListeningEnabled =>
      _automaticHandsFreeListeningEnabled;
  bool get userQuestionInProgress => _activeUserQuestions > 0;

  Future<void> initialize() async {
    final savedLanguage = _settingsRepository.loadLanguageCode();
    if (savedLanguage != null &&
        AppConfig.supportedLanguageCodes.contains(savedLanguage)) {
      _locale = Locale(savedLanguage);
    }

    _backendAddress =
        _settingsRepository.loadBackendAddress() ?? AppConfig.defaultApiBaseUrl;
    _proactiveObservationsEnabled = _settingsRepository
        .loadProactiveObservationsEnabled();
    _highContrastEnabled = _settingsRepository.loadHighContrastEnabled();
    _automaticHandsFreeListeningEnabled = _settingsRepository
        .loadAutomaticHandsFreeListeningEnabled();
    _history = await _historyRepository.load();
  }

  Future<void> setLocale(Locale locale) async {
    if (!AppConfig.supportedLanguageCodes.contains(locale.languageCode)) {
      return;
    }
    _locale = locale;
    notifyListeners();
    await _settingsRepository.saveLanguageCode(locale.languageCode);
  }

  Future<void> setBackendAddress(String value) async {
    _backendAddress = value.trim().replaceAll(RegExp(r'/+$'), '');
    notifyListeners();
    await _settingsRepository.saveBackendAddress(_backendAddress);
  }

  Future<void> setProactiveObservationsEnabled(bool value) async {
    if (_proactiveObservationsEnabled == value) return;
    _proactiveObservationsEnabled = value;
    notifyListeners();
    await _settingsRepository.saveProactiveObservationsEnabled(value);
  }

  Future<void> setHighContrastEnabled(bool value) async {
    if (_highContrastEnabled == value) return;
    _highContrastEnabled = value;
    notifyListeners();
    await _settingsRepository.saveHighContrastEnabled(value);
  }

  Future<void> setAutomaticHandsFreeListeningEnabled(bool value) async {
    if (_automaticHandsFreeListeningEnabled == value) return;
    _automaticHandsFreeListeningEnabled = value;
    notifyListeners();
    await _settingsRepository.saveAutomaticHandsFreeListeningEnabled(value);
  }

  void beginUserQuestion() {
    _activeUserQuestions++;
    notifyListeners();
  }

  void endUserQuestion() {
    if (_activeUserQuestions == 0) return;
    _activeUserQuestions--;
    notifyListeners();
  }

  Future<void> addHistory(HistoryEntry entry) async {
    _history = [entry, ..._history];
    notifyListeners();
    await _historyRepository.save(_history);
  }

  Future<void> clearHistory() async {
    _history = const [];
    notifyListeners();
    await _historyRepository.save(_history);
  }
}
