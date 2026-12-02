import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/voice_command_recognizer.dart';

void main() {
  final recognizer = VoiceCommandRecognizer();

  test('recognizes bounded English and French application commands', () {
    const cases = <(String, String, VoiceCommandIntent)>[
      ('Open the live camera', 'en', VoiceCommandIntent.openLiveCamera),
      (
        'Can you please open the live camera?',
        'en',
        VoiceCommandIntent.openLiveCamera,
      ),
      (
        'Could you please start the camera?',
        'en',
        VoiceCommandIntent.startCamera,
      ),
      ('Please stop the camera', 'en', VoiceCommandIntent.stopCamera),
      ('Use memory please', 'en', VoiceCommandIntent.openMemory),
      (
        'Est-ce que tu peux ouvrir la caméra en direct ?',
        'fr',
        VoiceCommandIntent.openLiveCamera,
      ),
      (
        "Pourrais-tu arrêter la caméra, s'il te plaît ?",
        'fr',
        VoiceCommandIntent.stopCamera,
      ),
      ('Arrête la caméra', 'fr', VoiceCommandIntent.stopCamera),
      ('Ouvre la mémoire visuelle', 'fr', VoiceCommandIntent.openMemory),
      ("Reviens à l'assistant", 'fr', VoiceCommandIntent.returnToAssistant),
    ];

    for (final (utterance, language, expected) in cases) {
      expect(
        recognizer.match(utterance, language)?.intent,
        expected,
        reason: utterance,
      );
    }
  });

  test('recognizes Modern Standard Arabic and Lebanese commands', () {
    const cases = <(String, VoiceCommandIntent)>[
      ('افتح الكاميرا المباشرة', VoiceCommandIntent.openLiveCamera),
      (
        'ممكن لو سمحت افتح الكاميرا المباشرة',
        VoiceCommandIntent.openLiveCamera,
      ),
      ('إذا فيك بلّش الكاميرا', VoiceCommandIntent.startCamera),
      ('فيكي طفي الكاميرا لو سمحتي', VoiceCommandIntent.stopCamera),
      ('فيك تفتح الكاميرا؟', VoiceCommandIntent.openLiveCamera),
      ('فيكي تفتحي الكاميرا؟', VoiceCommandIntent.openLiveCamera),
      ('بتقدر تشغل الكاميرا؟', VoiceCommandIntent.startCamera),
      ('بتقدري تشغلي الكاميرا؟', VoiceCommandIntent.startCamera),
      ('فيك تسكر الكاميرا؟', VoiceCommandIntent.stopCamera),
      ('فيكي تسكري الكاميرا؟', VoiceCommandIntent.stopCamera),
      ('بتقدر توقف الكاميرا؟', VoiceCommandIntent.stopCamera),
      ('بتقدري توقفي الكاميرا؟', VoiceCommandIntent.stopCamera),
      ('شغل الكاميرا', VoiceCommandIntent.startCamera),
      ('بلش الكاميرا', VoiceCommandIntent.startCamera),
      ('طفي الكاميرا', VoiceCommandIntent.stopCamera),
      ('افتح الذاكرة البصرية', VoiceCommandIntent.openMemory),
      ('روح عالوضع المباشر', VoiceCommandIntent.switchToLiveMode),
      ('ارجع للمساعد', VoiceCommandIntent.returnToAssistant),
      ('بطل تسمع', VoiceCommandIntent.stopListening),
    ];

    for (final (utterance, expected) in cases) {
      expect(
        recognizer.match(utterance, 'ar')?.intent,
        expected,
        reason: utterance,
      );
    }
  });

  test('does not capture ordinary questions or substring lookalikes', () {
    const ordinaryQuestions = [
      'Is the camera on the table?',
      'What did I see in my memory yesterday?',
      'Can you tell me how to stop listening to background noise?',
      'Please open the live camera and describe the whole room carefully',
      'camera',
    ];

    for (final utterance in ordinaryQuestions) {
      expect(recognizer.match(utterance, 'en'), isNull, reason: utterance);
    }
  });

  test('rejects negated or ambiguous command-shaped utterances', () {
    const unsafe = <(String, String)>[
      ('Can you please not open the live camera?', 'en'),
      ("NORYA, don't stop the camera", 'en'),
      ('Could you never start the camera?', 'en'),
      ('Est-ce que tu peux ne pas démarrer la caméra ?', 'fr'),
      ("N'ouvre pas la caméra en direct", 'fr'),
      ('ممكن ما تفتح الكاميرا المباشرة', 'ar'),
      ('لو سمحت لا توقف الكاميرا', 'ar'),
      ('ما فيك تفتح الكاميرا', 'ar'),
      ('مش فيكي تفتحي الكاميرا', 'ar'),
      ('ليش فيك تفتح الكاميرا؟', 'ar'),
      ('كيف فيكي تفتحي الكاميرا؟', 'ar'),
      ('فيك تفتح باب الكاميرا؟', 'ar'),
      ('فيك تشرحلي شو قدامي؟', 'ar'),
      ('Can you open the camera or memory?', 'en'),
    ];

    for (final (utterance, language) in unsafe) {
      expect(recognizer.match(utterance, language), isNull, reason: utterance);
    }
  });

  test('rejects overlong utterances before command matching', () {
    final longUtterance = '${List.filled(13, 'please').join(' ')} stop camera';
    expect(recognizer.match(longUtterance, 'en'), isNull);
  });
}
