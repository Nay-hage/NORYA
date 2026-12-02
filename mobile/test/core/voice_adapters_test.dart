import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/voice/voice_adapters.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('com.multimediaai.zela/voice');

  tearDown(() async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
  });

  test('orders Premium and Enhanced voices ahead of default voices', () async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          expect(call.method, 'voices');
          return [
            {
              'identifier': 'default-ar',
              'name': 'Default Arabic',
              'language': 'ar-LB',
              'quality': 'default',
            },
            {
              'identifier': 'premium-ar',
              'name': 'Premium Arabic',
              'language': 'ar-LB',
              'quality': 'premium',
            },
            {
              'identifier': 'enhanced-ar',
              'name': 'Enhanced Arabic',
              'language': 'ar-LB',
              'quality': 'enhanced',
            },
          ];
        });

    final voices = await AppleSpeechSynthesizerAdapter().voices();

    expect(voices.map((voice) => voice.identifier), [
      'premium-ar',
      'enhanced-ar',
      'default-ar',
    ]);
    expect(voices.first.quality, SpeechVoiceQuality.premium);
  });

  test('prefers Lebanese Arabic then orders fallback by quality', () {
    const voices = [
      SpeechVoice(
        identifier: 'standard-lb',
        name: 'Standard Lebanese Arabic',
        language: 'ar-LB',
      ),
      SpeechVoice(
        identifier: 'enhanced-ae',
        name: 'Enhanced Emirati Arabic',
        language: 'ar-AE',
        quality: SpeechVoiceQuality.enhanced,
      ),
      SpeechVoice(
        identifier: 'premium-sa',
        name: 'Premium Saudi Arabic',
        language: 'ar-SA',
        quality: SpeechVoiceQuality.premium,
      ),
    ];

    expect(selectSynthesisVoice(voices, 'ar')?.identifier, 'standard-lb');
    expect(
      selectSynthesisVoice(
        voices.where((voice) => voice.language != 'ar-LB').toList(),
        'ar',
      )?.identifier,
      'premium-sa',
    );
  });

  test('retrieves selected and installed Arabic voice diagnostics', () async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          expect(call.method, 'voiceDiagnostics');
          return {
            'selectedVoice': {
              'identifier': 'selected-lb',
              'name': 'Lebanese Arabic',
              'language': 'ar-LB',
              'quality': 'enhanced',
            },
            'voices': [
              {
                'identifier': 'selected-lb',
                'name': 'Lebanese Arabic',
                'language': 'ar-LB',
                'quality': 'enhanced',
              },
              {
                'identifier': 'english',
                'name': 'English',
                'language': 'en-US',
                'quality': 'premium',
              },
            ],
          };
        });

    final diagnostics = await AppleSpeechSynthesizerAdapter().diagnostics();

    expect(diagnostics.selectedVoice?.identifier, 'selected-lb');
    expect(diagnostics.selectedVoice?.quality, SpeechVoiceQuality.enhanced);
    expect(diagnostics.arabicVoices.map((voice) => voice.identifier), [
      'selected-lb',
    ]);
  });

  test('preserves locale-first English and French synthesis selection', () {
    const voices = [
      SpeechVoice(
        identifier: 'premium-en-gb',
        name: 'Premium British English',
        language: 'en-GB',
        quality: SpeechVoiceQuality.premium,
      ),
      SpeechVoice(
        identifier: 'standard-en-us',
        name: 'Standard American English',
        language: 'en-US',
      ),
      SpeechVoice(
        identifier: 'premium-fr-ca',
        name: 'Premium Canadian French',
        language: 'fr-CA',
        quality: SpeechVoiceQuality.premium,
      ),
      SpeechVoice(
        identifier: 'standard-fr-fr',
        name: 'Standard French',
        language: 'fr-FR',
      ),
    ];

    expect(selectSynthesisVoice(voices, 'en')?.identifier, 'standard-en-us');
    expect(selectSynthesisVoice(voices, 'fr')?.identifier, 'standard-fr-fr');
  });

  test('treats an absent quality field as a standard voice', () async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          return [
            {
              'identifier': 'legacy-en',
              'name': 'Legacy English',
              'language': 'en-US',
            },
          ];
        });

    final voices = await AppleSpeechSynthesizerAdapter().voices();

    expect(voices.single.quality, SpeechVoiceQuality.standard);
  });

  test(
    'preserves multilingual text and supplies locale for fallback',
    () async {
      MethodCall? speakCall;
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (call) async {
            if (call.method == 'voices') {
              return [
                {
                  'identifier': 'enhanced-ar',
                  'name': 'Enhanced Arabic',
                  'language': 'ar-LB',
                  'quality': 'enhanced',
                },
              ];
            }
            speakCall = call;
            return 'completed';
          });
      final adapter = AppleSpeechSynthesizerAdapter();
      await adapter.voices();
      const spokenText = 'يظهر AirPods Pro وبجانبه نص Entrée réservée.';

      final outcome = await adapter.speak(
        text: spokenText,
        voiceIdentifier: 'enhanced-ar',
      );

      expect(outcome, 'completed');
      expect(speakCall?.method, 'speak');
      expect(speakCall?.arguments, {
        'text': spokenText,
        'voiceIdentifier': 'enhanced-ar',
        'language': 'ar-LB',
      });
    },
  );

  test('retains interruption and platform error behavior', () async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          if (call.method == 'speak') return null;
          throw PlatformException(code: 'unavailable');
        });
    final adapter = AppleSpeechSynthesizerAdapter();

    expect(
      await adapter.speak(text: 'Hello', voiceIdentifier: 'missing'),
      'interrupted',
    );
    await expectLater(
      adapter.voices(),
      throwsA(
        isA<VoiceAdapterException>().having(
          (error) => error.code,
          'code',
          'speech_voice_unavailable',
        ),
      ),
    );
  });
}
