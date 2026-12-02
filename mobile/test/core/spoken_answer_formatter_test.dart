import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/spoken_answer_formatter.dart';

void main() {
  test('formats an English answer without speaking evidence metadata', () {
    const answer =
        'In a stored image, a laptop is open on a desk, captured at '
        '2026-11-21T15:01:00+02:00. Frame ID: 59. Similarity: 0.87.';

    expect(
      SpokenAnswerFormatter.format(answer, 'en'),
      'A laptop is open on a desk, captured on November 21, 2026 at 3:01 PM.',
    );
  });

  test('formats a French answer without speaking evidence metadata', () {
    const answer =
        'Dans une image enregistrée, une bouteille est sur la table, '
        'capturée à 2026-11-21T15:01:00+02:00. Image no 60. '
        'Similarité : 0,91.';

    expect(
      SpokenAnswerFormatter.format(answer, 'fr-FR'),
      'Une bouteille est sur la table, capturée le 21 novembre 2026 à 15:01.',
    );
  });

  test('formats an Arabic answer without speaking evidence metadata', () {
    const answer =
        'في صورة محفوظة، تظهر علبة مناديل على الطاولة، تم التقاطها في '
        '2026-11-21T15:01:00+02:00. رقم الإطار: 61. درجة التشابه: 0.89.';

    expect(
      SpokenAnswerFormatter.format(answer, 'ar'),
      'تظهر علبة مناديل على الطاولة، تم التقاطها بتاريخ ٢١ نوفمبر ٢٠٢٦ الساعة ٣:٠١ مساءً.',
    );
  });

  test('preserves meaningful dates and ordinary answer content', () {
    const answer =
        'The label says the product expires on 2026-11-21 and contains nuts.';

    expect(SpokenAnswerFormatter.format(answer, 'en'), answer);
  });

  test('converts an English 24-hour capture time to 12-hour speech', () {
    const answer = 'Captured at 15:01:03.621670.';

    expect(SpokenAnswerFormatter.format(answer, 'en'), 'Captured at 3:01 PM.');
  });

  test('formats midnight and noon correctly in English', () {
    expect(
      SpokenAnswerFormatter.format('Captured at 00:05:59.123.', 'en'),
      'Captured at 12:05 AM.',
    );
    expect(
      SpokenAnswerFormatter.format('Captured at 12:00:01.', 'en'),
      'Captured at 12:00 PM.',
    );
  });

  test('removes seconds from a French capture time', () {
    const answer = 'Image capturée hier à 15:01:03.621670.';

    expect(
      SpokenAnswerFormatter.format(answer, 'fr'),
      'Image capturée hier à 15:01.',
    );
  });

  test('localizes an Arabic capture time and digits', () {
    const answer = 'تم التقاطها الساعة 15:01:03.621670.';

    expect(
      SpokenAnswerFormatter.format(answer, 'ar-LB'),
      'تم التقاطها الساعة ٣:٠١ مساءً.',
    );
  });

  test('preserves unrelated numbers and timestamp-like text', () {
    const answer =
        'The reading is 42 and the system log time is 15:01:03.621670.';

    expect(SpokenAnswerFormatter.format(answer, 'en'), answer);
  });

  test('preserves an already natural time expression', () {
    const answer = 'Captured at 3:01 PM yesterday.';

    expect(SpokenAnswerFormatter.format(answer, 'en'), answer);
  });

  test('preserves date references while formatting their capture time', () {
    expect(
      SpokenAnswerFormatter.format('Captured yesterday at 18:45:20.500.', 'en'),
      'Captured yesterday at 6:45 PM.',
    );
    expect(
      SpokenAnswerFormatter.format('تم التقاطها اليوم الساعة 08:07:09.', 'ar'),
      'تم التقاطها اليوم الساعة ٨:٠٧ صباحًا.',
    );
  });
}
