import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_ar.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_en.dart';
import 'package:multimedia_ai/l10n/generated/app_localizations_fr.dart';

void main() {
  test('face-blurring scope and limitations are localized', () {
    final english = AppLocalizationsEn();
    final french = AppLocalizationsFr();
    final arabic = AppLocalizationsAr();

    expect(english.faceBlurring, contains('newly stored'));
    expect(english.faceBlurringHelp, contains('does not guarantee anonymity'));
    expect(french.faceBlurring, contains('nouvelles images'));
    expect(french.faceBlurringHelp, contains('ne garantit pas'));
    expect(arabic.faceBlurring, contains('الصور الجديدة'));
    expect(arabic.faceBlurringHelp, contains('لا يضمن'));
  });
}
