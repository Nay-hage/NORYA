import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../domain/history_entry.dart';

abstract interface class HistoryRepository {
  Future<List<HistoryEntry>> load();
  Future<void> save(List<HistoryEntry> entries);
}

class LocalHistoryRepository implements HistoryRepository {
  LocalHistoryRepository(this._preferences);

  static const _storageKey = 'question_answer_history_v1';
  static const _maximumEntries = 100;

  final SharedPreferences _preferences;

  @override
  Future<List<HistoryEntry>> load() async {
    final stored = _preferences.getString(_storageKey);
    if (stored == null || stored.isEmpty) return [];

    try {
      final decoded = jsonDecode(stored) as List<dynamic>;
      return decoded
          .map((item) => HistoryEntry.fromJson(item as Map<String, dynamic>))
          .toList(growable: false);
    } on FormatException {
      return [];
    } on TypeError {
      return [];
    }
  }

  @override
  Future<void> save(List<HistoryEntry> entries) async {
    await _preferences.setString(
      _storageKey,
      jsonEncode(
        entries
            .take(_maximumEntries)
            .map((entry) => entry.toJson())
            .toList(growable: false),
      ),
    );
  }
}
