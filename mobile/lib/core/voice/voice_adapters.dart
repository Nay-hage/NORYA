import 'package:flutter/services.dart';
import 'package:speech_to_text/speech_recognition_error.dart';
import 'package:speech_to_text/speech_to_text.dart';

class RecognitionLocale {
  const RecognitionLocale({required this.id, required this.name});

  final String id;
  final String name;
}

class RecognizedSpeech {
  const RecognizedSpeech({required this.text, required this.isFinal});

  final String text;
  final bool isFinal;
}

class SpeechVoice {
  const SpeechVoice({
    required this.identifier,
    required this.name,
    required this.language,
    this.quality = SpeechVoiceQuality.standard,
  });

  final String identifier;
  final String name;
  final String language;
  final SpeechVoiceQuality quality;
}

enum SpeechVoiceQuality { standard, enhanced, premium }

/// Selects an installed synthesis voice without affecting recognition locales.
///
/// English and French retain their existing locale-first behavior. Arabic
/// prefers Lebanese voices for dialect compatibility, orders those voices by
/// quality, then falls back to other Arabic voices by quality and locale.
SpeechVoice? selectSynthesisVoice(List<SpeechVoice> voices, String language) {
  final languageCode = _normalizedLanguageCode(language);
  final matches = voices
      .where((voice) => _normalizedLanguageCode(voice.language) == languageCode)
      .toList(growable: false);
  if (matches.isEmpty) return null;

  final preferredLocales = switch (languageCode) {
    'fr' => const ['fr-fr', 'fr-ca'],
    'ar' => const ['ar-lb', 'ar-sa', 'ar-ae'],
    _ => const ['en-us', 'en-gb'],
  };

  if (languageCode == 'ar') {
    final originalPositions = <String, int>{
      for (final (index, voice) in matches.indexed) voice.identifier: index,
    };
    final sorted = matches.toList()
      ..sort((left, right) {
        final dialectOrder = _arabicDialectRank(left.language)
            .compareTo(_arabicDialectRank(right.language));
        if (dialectOrder != 0) return dialectOrder;
        final qualityOrder = _speechVoiceQualityRank(right.quality)
            .compareTo(_speechVoiceQualityRank(left.quality));
        if (qualityOrder != 0) return qualityOrder;
        final localeOrder = _localePreferenceRank(
          left.language,
          preferredLocales,
        ).compareTo(_localePreferenceRank(right.language, preferredLocales));
        if (localeOrder != 0) return localeOrder;
        return originalPositions[left.identifier]!.compareTo(
          originalPositions[right.identifier]!,
        );
      });
    return sorted.first;
  }

  for (final locale in preferredLocales) {
    for (final voice in matches) {
      if (_normalizeLocale(voice.language) == locale) return voice;
    }
  }
  return matches.first;
}

int _arabicDialectRank(String locale) =>
    _normalizeLocale(locale) == 'ar-lb' ? 0 : 1;

int _speechVoiceQualityRank(SpeechVoiceQuality quality) => switch (quality) {
  SpeechVoiceQuality.premium => 3,
  SpeechVoiceQuality.enhanced => 2,
  SpeechVoiceQuality.standard => 1,
};

int _localePreferenceRank(String locale, List<String> preferredLocales) {
  final index = preferredLocales.indexOf(_normalizeLocale(locale));
  return index == -1 ? preferredLocales.length : index;
}

String _normalizedLanguageCode(String locale) =>
    _normalizeLocale(locale).split('-').first;

String _normalizeLocale(String locale) =>
    locale.replaceAll('_', '-').toLowerCase();

class VoiceAdapterException implements Exception {
  const VoiceAdapterException(this.code);

  final String code;
}

abstract class SpeechRecognizerAdapter {
  Future<void> initialize();

  Future<List<RecognitionLocale>> locales();

  Future<void> listen({
    required String localeId,
    required void Function(RecognizedSpeech result) onResult,
    required void Function(String status) onStatus,
    required void Function(String errorCode) onError,
  });

  Future<void> stop();

  Future<void> cancel();

  Future<void> dispose();
}

abstract class SpeechSynthesizerAdapter {
  Future<List<SpeechVoice>> voices();

  Future<String> speak({required String text, required String voiceIdentifier});

  Future<void> stop();

  Future<void> dispose();
}

abstract interface class SpeechSynthesizerDiagnosticsAdapter {
  Future<SpeechVoiceDiagnostics> diagnostics();
}

class SpeechVoiceDiagnostics {
  const SpeechVoiceDiagnostics({
    this.selectedVoice,
    this.arabicVoices = const [],
  });

  final SpeechVoice? selectedVoice;
  final List<SpeechVoice> arabicVoices;
}

class AppleSpeechRecognizerAdapter implements SpeechRecognizerAdapter {
  AppleSpeechRecognizerAdapter({SpeechToText? speech})
    : _speech = speech ?? SpeechToText();

  static const _voiceChannel = MethodChannel('com.multimediaai.zela/voice');

  final SpeechToText _speech;
  bool _initialized = false;
  void Function(String status)? _onStatus;
  void Function(String errorCode)? _onError;

  @override
  Future<void> initialize() async {
    if (_initialized) return;
    final ready = await _speech.initialize(
      onStatus: (status) => _onStatus?.call(status),
      onError: _handleError,
    );
    if (!ready) {
      throw VoiceAdapterException(await _permissionError());
    }
    _initialized = true;
  }

  @override
  Future<List<RecognitionLocale>> locales() async {
    await initialize();
    final values = await _speech.locales();
    return values
        .map(
          (locale) => RecognitionLocale(id: locale.localeId, name: locale.name),
        )
        .toList(growable: false);
  }

  @override
  Future<void> listen({
    required String localeId,
    required void Function(RecognizedSpeech result) onResult,
    required void Function(String status) onStatus,
    required void Function(String errorCode) onError,
  }) async {
    await initialize();
    _onStatus = onStatus;
    _onError = onError;
    try {
      await _speech.listen(
        onResult: (result) => onResult(
          RecognizedSpeech(
            text: result.recognizedWords,
            isFinal: result.finalResult,
          ),
        ),
        listenOptions: SpeechListenOptions(
          cancelOnError: true,
          partialResults: true,
          listenMode: ListenMode.dictation,
          autoPunctuation: true,
          pauseFor: const Duration(seconds: 2),
          listenFor: const Duration(seconds: 30),
          localeId: localeId,
        ),
      );
    } catch (_) {
      throw const VoiceAdapterException('speech_recognition_failed');
    }
  }

  void _handleError(SpeechRecognitionError error) {
    _onError?.call(_mapError(error.errorMsg));
  }

  String _mapError(String value) {
    final error = value.toLowerCase();
    if (error.contains('permission') || error.contains('disabled')) {
      return 'speech_permission_denied';
    }
    if (error.contains('language')) return 'speech_language_unavailable';
    if (error.contains('network') || error.contains('server')) {
      return 'speech_network_unavailable';
    }
    if (error.contains('no_match') || error.contains('timeout')) {
      return 'speech_not_recognized';
    }
    if (error.contains('busy')) return 'speech_busy';
    return 'speech_recognition_failed';
  }

  Future<String> _permissionError() async {
    try {
      final status = await _voiceChannel.invokeMapMethod<String, dynamic>(
        'permissionStatus',
      );
      if (status?['microphone'] == 'denied') {
        return 'microphone_permission_denied';
      }
      if (status?['speechRecognition'] == 'denied' ||
          status?['speechRecognition'] == 'restricted') {
        return 'speech_permission_denied';
      }
    } catch (_) {}
    return 'speech_permission_denied';
  }

  @override
  Future<void> stop() => _speech.stop();

  @override
  Future<void> cancel() => _speech.cancel();

  @override
  Future<void> dispose() async {
    _onStatus = null;
    _onError = null;
    await cancel();
  }
}

class AppleSpeechSynthesizerAdapter
    implements SpeechSynthesizerAdapter, SpeechSynthesizerDiagnosticsAdapter {
  static const _channel = MethodChannel('com.multimediaai.zela/voice');
  final Map<String, String> _voiceLanguages = {};

  @override
  Future<List<SpeechVoice>> voices() async {
    try {
      final values = await _channel.invokeListMethod<dynamic>('voices') ?? [];
      final voices = values
          .whereType<Map<dynamic, dynamic>>()
          .map(
            (voice) => SpeechVoice(
              identifier: voice['identifier'] as String,
              name: voice['name'] as String,
              language: voice['language'] as String,
              quality: _parseVoiceQuality(voice['quality']),
            ),
          )
          .toList();
      final originalPositions = <String, int>{
        for (final (index, voice) in voices.indexed) voice.identifier: index,
      };
      voices.sort((left, right) {
        final qualityOrder = _qualityRank(right.quality)
            .compareTo(_qualityRank(left.quality));
        if (qualityOrder != 0) return qualityOrder;
        return originalPositions[left.identifier]!.compareTo(
          originalPositions[right.identifier]!,
        );
      });
      _voiceLanguages
        ..clear()
        ..addEntries(
          voices.map((voice) => MapEntry(voice.identifier, voice.language)),
        );
      return List.unmodifiable(voices);
    } on PlatformException {
      throw const VoiceAdapterException('speech_voice_unavailable');
    } on MissingPluginException {
      throw const VoiceAdapterException('speech_voice_unavailable');
    }
  }

  @override
  Future<SpeechVoiceDiagnostics> diagnostics() async {
    try {
      final value = await _channel.invokeMapMethod<String, dynamic>(
        'voiceDiagnostics',
      );
      final available = (value?['voices'] as List<dynamic>? ?? const [])
          .whereType<Map<dynamic, dynamic>>()
          .map(_parseVoice)
          .where((voice) => _normalizedLanguageCode(voice.language) == 'ar')
          .toList(growable: false);
      final selectedValue = value?['selectedVoice'];
      final selected = selectedValue is Map<dynamic, dynamic>
          ? _parseVoice(selectedValue)
          : null;
      return SpeechVoiceDiagnostics(
        selectedVoice: selected,
        arabicVoices: List.unmodifiable(available),
      );
    } on PlatformException {
      throw const VoiceAdapterException('speech_voice_unavailable');
    } on MissingPluginException {
      throw const VoiceAdapterException('speech_voice_unavailable');
    }
  }

  @override
  Future<String> speak({
    required String text,
    required String voiceIdentifier,
  }) async {
    try {
      final language = _voiceLanguages[voiceIdentifier];
      final arguments = <String, String>{
        'text': text,
        'voiceIdentifier': voiceIdentifier,
      };
      if (language != null) arguments['language'] = language;
      return await _channel.invokeMethod<String>('speak', arguments) ??
          'interrupted';
    } on PlatformException {
      throw const VoiceAdapterException('speech_playback_failed');
    } on MissingPluginException {
      throw const VoiceAdapterException('speech_voice_unavailable');
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _channel.invokeMethod<void>('stop');
    } on PlatformException {
      return;
    } on MissingPluginException {
      return;
    }
  }

  @override
  Future<void> dispose() => stop();

  static SpeechVoiceQuality _parseVoiceQuality(Object? value) {
    return switch (value) {
      'premium' => SpeechVoiceQuality.premium,
      'enhanced' => SpeechVoiceQuality.enhanced,
      _ => SpeechVoiceQuality.standard,
    };
  }

  static SpeechVoice _parseVoice(Map<dynamic, dynamic> voice) => SpeechVoice(
    identifier: voice['identifier'] as String,
    name: voice['name'] as String,
    language: voice['language'] as String,
    quality: _parseVoiceQuality(voice['quality']),
  );

  static int _qualityRank(SpeechVoiceQuality quality) {
    return _speechVoiceQualityRank(quality);
  }
}
