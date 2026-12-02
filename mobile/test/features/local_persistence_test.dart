import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/api/ask_models.dart';
import 'package:multimedia_ai/features/history/data/history_repository.dart';
import 'package:multimedia_ai/features/history/domain/history_entry.dart';
import 'package:multimedia_ai/features/settings/data/settings_repository.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  test('question and answer history persists locally', () async {
    final preferences = await SharedPreferences.getInstance();
    final repository = LocalHistoryRepository(preferences);
    final entry = HistoryEntry(
      id: 'entry-1',
      question: 'Où est mon téléphone ?',
      answer: 'Il a été vu sur le bureau.',
      language: 'fr',
      createdAt: DateTime.utc(2026, 11, 17),
      uncertain: false,
      evidence: const [
        AskEvidence(
          frameId: 48,
          timestamp: '2026-11-16T20:10:00',
          similarity: 0.84,
        ),
      ],
    );

    await repository.save([entry]);
    final restored = await repository.load();

    expect(restored, hasLength(1));
    expect(restored.single.question, entry.question);
    expect(restored.single.evidence.single.frameId, 48);
  });

  test(
    'backend, language, proactive, contrast, and voice preferences persist',
    () async {
      final preferences = await SharedPreferences.getInstance();
      final repository = SettingsRepository(preferences);

      await repository.saveBackendAddress('http://192.168.1.20:8000');
      await repository.saveLanguageCode('ar');
      expect(repository.loadProactiveObservationsEnabled(), isFalse);
      expect(repository.loadHighContrastEnabled(), isFalse);
      expect(repository.loadAutomaticHandsFreeListeningEnabled(), isFalse);
      await repository.saveProactiveObservationsEnabled(true);
      await repository.saveHighContrastEnabled(true);
      await repository.saveAutomaticHandsFreeListeningEnabled(true);

      expect(repository.loadBackendAddress(), 'http://192.168.1.20:8000');
      expect(repository.loadLanguageCode(), 'ar');
      expect(repository.loadProactiveObservationsEnabled(), isTrue);
      expect(repository.loadHighContrastEnabled(), isTrue);
      expect(repository.loadAutomaticHandsFreeListeningEnabled(), isTrue);
    },
  );
}
