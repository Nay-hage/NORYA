import 'voice_command_recognizer.dart';

class WakePhraseMatch {
  const WakePhraseMatch({required this.wakePhrase, required this.remainder});

  final String wakePhrase;
  final String remainder;
}

class WakePhraseMatcher {
  static const int maximumCharacters = 160;
  static const int maximumWords = 12;

  static const _noryaVariants = {
    'norya',
    'noria',
    'norea',
    'nora',
    'nuria',
    'nouria',
    'noryah',
    'nor ya',
    'نوريا',
    'نورا',
    'نوريه',
  };

  static const _greetings = {
    'en': {'hey', 'hello'},
    'fr': {'bonjour', 'salut', 'allo'},
    'ar': {'مرحبا', 'اهلا', 'هلا', 'هاي'},
  };
  final VoiceCommandRecognizer _commandRecognizer = VoiceCommandRecognizer();

  bool matches(String transcript, String language) {
    return match(transcript, language) != null;
  }

  WakePhraseMatch? match(String transcript, String language) {
    if (transcript.length > maximumCharacters) return null;
    final normalized = VoiceCommandRecognizer.normalize(transcript);
    if (normalized.isEmpty || normalized.split(' ').length > maximumWords) {
      return null;
    }

    final alias = _matchingPrefix(normalized, _noryaVariants);
    if (alias != null) {
      return WakePhraseMatch(
        wakePhrase: alias,
        remainder: _remainder(normalized, alias),
      );
    }

    final greetings = {
      ...?_greetings[language],
      ..._greetings.values.expand((values) => values),
    };
    final greeting = _matchingPrefix(normalized, greetings);
    if (greeting == null) return null;
    final afterGreeting = _remainder(normalized, greeting);
    if (afterGreeting.isEmpty) {
      return WakePhraseMatch(wakePhrase: greeting, remainder: '');
    }

    final greetedAlias = _matchingPrefix(afterGreeting, _noryaVariants);
    if (greetedAlias != null) {
      return WakePhraseMatch(
        wakePhrase: '$greeting $greetedAlias',
        remainder: _remainder(afterGreeting, greetedAlias),
      );
    }

    // A standalone greeting is an approved wake phrase, but accepting every
    // trailing phrase would turn ordinary speech such as "hey everyone" into
    // a wake event. Only the bounded local command vocabulary may be combined
    // directly with a greeting that does not name NORYA.
    if (_commandRecognizer.match(afterGreeting, language) != null) {
      return WakePhraseMatch(wakePhrase: greeting, remainder: afterGreeting);
    }
    return null;
  }

  String? _matchingPrefix(String value, Set<String> phrases) {
    final ordered = phrases.toList()
      ..sort((left, right) => right.length.compareTo(left.length));
    for (final phrase in ordered) {
      if (value == phrase || value.startsWith('$phrase ')) return phrase;
    }
    return null;
  }

  String _remainder(String value, String prefix) =>
      value == prefix ? '' : value.substring(prefix.length).trim();
}
