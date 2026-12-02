import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

abstract final class FontLicenses {
  static bool _registered = false;

  static void register() {
    if (_registered) return;
    _registered = true;
    LicenseRegistry.addLicense(() async* {
      yield LicenseEntryWithLineBreaks(
        const ['Atkinson Hyperlegible Next'],
        await rootBundle.loadString(
          'assets/licenses/AtkinsonHyperlegibleNext-OFL.txt',
        ),
      );
      yield LicenseEntryWithLineBreaks(const [
        'Noto Sans Arabic',
      ], await rootBundle.loadString('assets/licenses/NotoSansArabic-OFL.txt'));
    });
  }
}
