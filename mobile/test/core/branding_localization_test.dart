import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_ar.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_en.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_fr.dart';

void main() {
  test('uses NORYA consistently in supported localizations', () {
    final localizations = [
      AppLocalizationsEn(),
      AppLocalizationsFr(),
      AppLocalizationsAr(),
    ];

    for (final l10n in localizations) {
      expect(l10n.appTitle, 'NORYA');
      expect(l10n.askButton, contains('NORYA'));
      expect(l10n.askByVoice, contains('NORYA'));
      expect(l10n.voiceListening, contains('NORYA'));
      expect(l10n.voiceProcessing, contains('NORYA'));
      expect(l10n.voiceSpeaking, contains('NORYA'));
      expect(l10n.connected, contains('NORYA'));
    }
  });
}
