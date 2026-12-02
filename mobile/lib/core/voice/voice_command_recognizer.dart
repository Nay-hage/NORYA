enum VoiceCommandIntent {
  openLiveCamera,
  startCamera,
  stopCamera,
  openMemory,
  switchToLiveMode,
  returnToAssistant,
  stopListening,
}

class VoiceCommandMatch {
  const VoiceCommandMatch({required this.intent, required this.normalizedText});

  final VoiceCommandIntent intent;
  final String normalizedText;
}

/// Recognizes a deliberately small set of local application commands.
///
/// Matching is exact after conservative normalization and removal of bounded
/// politeness words. It never uses unrestricted substring matching, sends no
/// text to a provider, and rejects long utterances so ordinary questions keep
/// flowing to the existing visual Q&A pipeline.
class VoiceCommandRecognizer {
  static const int maximumCharacters = 160;
  static const int maximumWords = 12;

  static const Map<VoiceCommandIntent, Set<String>> _phrases = {
    VoiceCommandIntent.openLiveCamera: {
      'open live camera',
      'open the live camera',
      'show live camera',
      'ouvre la camera en direct',
      'ouvre la camera live',
      'affiche la camera en direct',
      'ouvrir la camera en direct',
      'ouvrir la camera live',
      'افتح الكاميرا المباشرة',
      'افتح الكاميرا لايف',
      'افتحي الكاميرا',
      'افتحي الكاميرا المباشرة',
      'تفتح الكاميرا',
      'تفتحي الكاميرا',
      'تفتح الكاميرا المباشرة',
      'تفتحي الكاميرا المباشرة',
      'فرجيني الكاميرا المباشرة',
    },
    VoiceCommandIntent.startCamera: {
      'start camera',
      'start the camera',
      'turn on camera',
      'demarre la camera',
      'lance la camera',
      'active la camera',
      'demarrer la camera',
      'lancer la camera',
      'activer la camera',
      'شغل الكاميرا',
      'ابدأ الكاميرا',
      'ابدا الكاميرا',
      'بلش الكاميرا',
      'تشغل الكاميرا',
      'تشغلي الكاميرا',
    },
    VoiceCommandIntent.stopCamera: {
      'stop camera',
      'stop the camera',
      'turn off camera',
      'arrete la camera',
      'coupe la camera',
      'desactive la camera',
      'arreter la camera',
      'couper la camera',
      'desactiver la camera',
      'اوقف الكاميرا',
      'وقف الكاميرا',
      'سكر الكاميرا',
      'طفي الكاميرا',
      'تسكر الكاميرا',
      'تسكري الكاميرا',
      'توقف الكاميرا',
      'توقفي الكاميرا',
      'تطفي الكاميرا',
    },
    VoiceCommandIntent.openMemory: {
      'open memory',
      'open visual memory',
      'answer from memory',
      'answer me from memory',
      'use memory',
      'ouvre la memoire',
      'ouvre la memoire visuelle',
      'ouvrir la memoire',
      'ouvrir la memoire visuelle',
      'reponds depuis la memoire',
      'reponds moi depuis la memoire',
      'utilise la memoire',
      'افتح الذاكرة',
      'افتح الذاكرة البصرية',
      'جاوب من الذاكرة',
      'جاوبني من الذاكرة',
      'استعمل الذاكرة',
    },
    VoiceCommandIntent.switchToLiveMode: {
      'switch to live mode',
      'use live mode',
      'go live',
      'passe en mode direct',
      'passe au mode direct',
      'utilise le mode direct',
      'passer en mode direct',
      'passer au mode direct',
      'utiliser le mode direct',
      'حول للوضع المباشر',
      'انتقل للوضع المباشر',
      'روح عالوضع المباشر',
      'حط الوضع المباشر',
    },
    VoiceCommandIntent.returnToAssistant: {
      'go back to the assistant',
      'go back to assistant',
      'return to the assistant',
      'open the assistant',
      'reviens a l assistant',
      'retourne a l assistant',
      'ouvre l assistant',
      'revenir a l assistant',
      'retourner a l assistant',
      'ouvrir l assistant',
      'ارجع للمساعد',
      'روح للمساعد',
      'افتح المساعد',
    },
    VoiceCommandIntent.stopListening: {
      'stop listening',
      'stop hands free',
      'turn off hands free',
      'arrete d ecouter',
      'arrete le mode mains libres',
      'desactive le mode mains libres',
      'arreter d ecouter',
      'arreter le mode mains libres',
      'desactiver le mode mains libres',
      'اوقف الاستماع',
      'وقف الاستماع',
      'بطل تسمع',
      'طفي وضع بدون لمس',
    },
  };

  static const Set<String> _leadingPoliteness = {
    'please',
    'please norya',
    'norya please',
    'norya',
    'can you please',
    'can you',
    'could you please',
    'could you',
    'would you please',
    'would you',
    'please can you',
    'please could you',
    'please would you',
    's il te plait',
    's il vous plait',
    'norya s il te plait',
    'norya s il vous plait',
    'est ce que tu peux',
    'est ce que vous pouvez',
    'tu peux',
    'vous pouvez',
    'peux tu',
    'pouvez vous',
    'pourrais tu',
    'pourriez vous',
    'لو سمحت',
    'لو سمحتي',
    'من فضلك',
    'من فضلكي',
    'ممكن لو سمحت',
    'ممكن لو سمحتي',
    'ممكن',
    'اذا فيك',
    'اذا فيكي',
    'اذا بتريد',
    'اذا بتريدي',
    'فيك',
    'فيكي',
    'بتقدر',
    'بتقدري',
    'بليز',
    'يا نوريا',
    'يا نورا',
    'نوريا',
    'نورا',
  };

  static const Set<String> _trailingPoliteness = {
    'please',
    's il te plait',
    's il vous plait',
    'لو سمحت',
    'لو سمحتي',
    'من فضلك',
    'من فضلكي',
    'اذا فيك',
    'اذا فيكي',
    'بليز',
  };

  static const Set<String> _negationWords = {
    'no',
    'not',
    'never',
    'dont',
    'ne',
    'pas',
    'jamais',
    'لا',
    'ما',
    'مش',
    'مو',
  };

  VoiceCommandMatch? match(String utterance, String language) {
    if (utterance.length > maximumCharacters) return null;
    var normalized = normalize(utterance);
    if (normalized.isEmpty || _wordCount(normalized) > maximumWords) {
      return null;
    }
    if (_containsNegation(normalized)) return null;
    normalized = _stripPoliteness(normalized);
    if (normalized.isEmpty || _wordCount(normalized) > maximumWords) {
      return null;
    }

    for (final entry in _phrases.entries) {
      if (entry.value.contains(normalized)) {
        return VoiceCommandMatch(intent: entry.key, normalizedText: normalized);
      }
    }
    return null;
  }

  String _stripPoliteness(String value) {
    var result = value;
    final leading = _leadingPoliteness.toList()
      ..sort((left, right) => right.length.compareTo(left.length));
    for (final prefix in leading) {
      if (result == prefix) return result;
      if (result.startsWith('$prefix ')) {
        result = result.substring(prefix.length).trim();
        break;
      }
    }
    final trailing = _trailingPoliteness.toList()
      ..sort((left, right) => right.length.compareTo(left.length));
    for (final suffix in trailing) {
      if (result.endsWith(' $suffix')) {
        result = result.substring(0, result.length - suffix.length).trim();
        break;
      }
    }
    return result;
  }

  bool _containsNegation(String value) =>
      value.split(' ').any(_negationWords.contains);

  static int _wordCount(String value) => value.split(' ').length;

  static String normalize(String value) {
    return value
        .toLowerCase()
        .replaceAll(RegExp(r'[\u064B-\u065F\u0670\u0640]'), '')
        .replaceAll(RegExp(r'[أإآٱ]'), 'ا')
        .replaceAll('ؤ', 'و')
        .replaceAll('ئ', 'ي')
        .replaceAll(RegExp('[àáâäãå]'), 'a')
        .replaceAll(RegExp('[ç]'), 'c')
        .replaceAll(RegExp('[èéêë]'), 'e')
        .replaceAll(RegExp('[ìíîï]'), 'i')
        .replaceAll(RegExp('[òóôöõ]'), 'o')
        .replaceAll(RegExp('[ùúûü]'), 'u')
        .replaceAll(RegExp('[ýÿ]'), 'y')
        .replaceAll(RegExp(r"[’']"), ' ')
        .replaceAll(RegExp(r'[،؛؟]'), ' ')
        .replaceAll(RegExp(r'[^a-z\u0600-\u06ff\s]'), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }
}
