import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/wake_phrase_matcher.dart';

void main() {
  final matcher = WakePhraseMatcher();

  test('recognizes supported English French and Arabic greetings', () {
    const cases = [
      ('Hey', 'en'),
      ('Hello!', 'en'),
      ('Hey NORYA', 'en'),
      ('Hello NORYA', 'en'),
      ('NORYA', 'en'),
      ('Bonjour', 'fr'),
      ('Salut !', 'fr'),
      ('مرحبا', 'ar'),
      ('مرحباً؟', 'ar'),
      ('أهلاً', 'ar'),
    ];

    for (final (phrase, language) in cases) {
      expect(matcher.matches(phrase, language), isTrue, reason: phrase);
    }
  });

  test('accepts constrained NORYA transcription variations', () {
    const variations = [
      'Noria',
      'Norea',
      'Nuria',
      'Nora',
      'Nouria',
      'Noryah',
      'Nor Ya',
      'Hey Noria',
      'Salut Nouria',
      'نوريا',
    ];

    for (final phrase in variations) {
      expect(matcher.matches(phrase, 'en'), isTrue, reason: phrase);
    }
  });

  test('returns a bounded remainder for combined wake phrases', () {
    final command = matcher.match('Hey NORYA, open the live camera', 'en');
    final question = matcher.match('Bonjour Nuria où est mon téléphone', 'fr');
    final arabic = matcher.match('هلا نوريا افتح الذاكرة', 'ar');

    expect(command?.wakePhrase, 'hey norya');
    expect(command?.remainder, 'open the live camera');
    expect(question?.remainder, 'ou est mon telephone');
    expect(arabic?.remainder, 'افتح الذاكرة');
  });

  test('rejects unrelated words and expanded phrases', () {
    const unrelated = [
      'Norway',
      'normal',
      'good morning',
      'a beautiful story',
      'foo NORYA',
      'hey everyone',
    ];

    for (final phrase in unrelated) {
      expect(matcher.matches(phrase, 'en'), isFalse, reason: phrase);
    }
  });

  test('rejects aliases embedded inside other text and overlong input', () {
    expect(matcher.matches('please ask NORYA to open memory', 'en'), isFalse);
    expect(
      matcher.matches('${List.filled(13, 'hello').join(' ')} NORYA', 'en'),
      isFalse,
    );
  });
}
