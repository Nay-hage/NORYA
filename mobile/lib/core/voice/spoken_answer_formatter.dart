abstract final class SpokenAnswerFormatter {
  static const _datePrefix = r'(?:(\d{4})-(\d{2})-(\d{2})[T\s])?';
  static const _clockTime =
      r'([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?';

  static final _englishCaptureTime = RegExp(
    r'\b(captured|taken|recorded)(\s+(?:today|yesterday))?\s+(?:at|on)\s+' +
        _datePrefix +
        _clockTime +
        r'(?!\s*(?:AM|PM)\b)',
    caseSensitive: false,
  );

  static final _frenchCaptureTime = RegExp(
    r'\b(captur[ée]e?|prise|enregistr[ée]e?)(\s+(?:aujourd[’\x27]hui|hier))?\s+(?:à|le)\s+' +
        _datePrefix +
        _clockTime,
    caseSensitive: false,
  );

  static final _arabicCaptureTime = RegExp(
    r'((?:تم\s+)?التقاط(?:ها|\s+الصورة)?)(\s+(?:اليوم|أمس|امس|مبارح))?\s+(?:في|بتاريخ|الساعة)\s+' +
        _datePrefix +
        _clockTime,
  );

  static final _metadataSentence = RegExp(
    r'(^|[.!?؟]\s+)(?:(?:evidence|frame(?:\s+(?:id|number|no\.?))?|similarity(?:\s+score)?|timestamp)|(?:preuve|image\s+(?:n[°o]\.?|num[ée]ro)|identifiant\s+(?:de\s+l[’\x27]image|du\s+cadre)|similarit[ée]|horodatage)|(?:الدليل|الأدلة|رقم\s+(?:الإطار|الصورة)|درجة\s+التشابه|التشابه|وقت\s+الالتقاط|تاريخ\s+الالتقاط))\s*[:#：=]?(?:(?:\d\.\d)|[^.!?؟])*(?:[.!?؟]|$)',
    caseSensitive: false,
    multiLine: true,
  );

  static final _leadingContext = <String, RegExp>{
    'en': RegExp(
      r'^\s*(?:in|from)\s+(?:a|the)\s+(?:stored|saved|retrieved)\s+(?:image|frame)[,:]?\s*',
      caseSensitive: false,
    ),
    'fr': RegExp(
      r'^\s*(?:dans|sur|d[’\x27]apr[èe]s)\s+(?:une|l[’\x27])?\s*image\s+(?:enregistr[ée]e?|stock[ée]e?|retrouv[ée]e?)[,:،]?\s*',
      caseSensitive: false,
    ),
    'ar': RegExp(
      r'^\s*في\s+(?:إحدى\s+)?(?:ال)?(?:صورة|إطار)\s+(?:محفوظة|محفوظ|مخزنة|مخزن|مسترجعة|مسترجع)[،,:]?\s*',
    ),
  };

  static String format(String answer, String language) {
    var spoken = answer.trim();
    final languageCode = language.toLowerCase().split(RegExp('[-_]')).first;
    spoken = spoken.replaceFirst(
      _leadingContext[languageCode] ?? _leadingContext['en']!,
      '',
    );
    spoken = _formatCaptureTimes(spoken, languageCode);
    while (true) {
      final cleaned = spoken.replaceAllMapped(
        _metadataSentence,
        (match) => match.group(1) ?? '',
      );
      if (cleaned == spoken) break;
      spoken = cleaned;
    }
    spoken = spoken
        .replaceAllMapped(
          RegExp(r'\s+([,،.;:!?؟])'),
          (match) => match.group(1)!,
        )
        .replaceAllMapped(
          RegExp(r'[,،]\s*([.!?؟])'),
          (match) => match.group(1)!,
        )
        .replaceAll(RegExp(r'\s{2,}'), ' ')
        .trim();

    if (spoken.isEmpty) {
      return switch (languageCode) {
        'fr' => 'Je ne suis pas sûr.',
        'ar' => 'لست متأكدًا.',
        _ => "I'm not sure.",
      };
    }

    return '${spoken[0].toUpperCase()}${spoken.substring(1)}';
  }

  static String _formatCaptureTimes(String text, String language) {
    return switch (language) {
      'fr' => text.replaceAllMapped(_frenchCaptureTime, (match) {
        final hour = int.parse(match.group(6)!);
        final minute = int.parse(match.group(7)!);
        final date = _captureDate(match);
        final dateText = date == null
            ? ''
            : ' le ${date.day} ${_frenchMonths[date.month - 1]} ${date.year}';
        return '${match.group(1)}${match.group(2) ?? ''}$dateText à '
            '${hour.toString().padLeft(2, '0')}:'
            '${minute.toString().padLeft(2, '0')}';
      }),
      'ar' => text.replaceAllMapped(_arabicCaptureTime, (match) {
        final hour = int.parse(match.group(6)!);
        final minute = int.parse(match.group(7)!);
        final date = _captureDate(match);
        final dateText = date == null
            ? ''
            : ' بتاريخ ${_toArabicDigits(date.day.toString())} '
                  '${_arabicMonths[date.month - 1]} '
                  '${_toArabicDigits(date.year.toString())}';
        final period = hour < 12 ? 'صباحًا' : 'مساءً';
        final hour12 = hour % 12 == 0 ? 12 : hour % 12;
        final time = '$hour12:${minute.toString().padLeft(2, '0')}';
        return '${match.group(1)}${match.group(2) ?? ''}$dateText الساعة '
            '${_toArabicDigits(time)} $period';
      }),
      _ => text.replaceAllMapped(_englishCaptureTime, (match) {
        final hour = int.parse(match.group(6)!);
        final minute = int.parse(match.group(7)!);
        final date = _captureDate(match);
        final dateText = date == null
            ? ''
            : ' on ${_englishMonths[date.month - 1]} ${date.day}, ${date.year}';
        final period = hour < 12 ? 'AM' : 'PM';
        final hour12 = hour % 12 == 0 ? 12 : hour % 12;
        return '${match.group(1)}${match.group(2) ?? ''}$dateText at '
            '$hour12:${minute.toString().padLeft(2, '0')} $period';
      }),
    };
  }

  static DateTime? _captureDate(Match match) {
    final yearText = match.group(3);
    final monthText = match.group(4);
    final dayText = match.group(5);
    if (yearText == null || monthText == null || dayText == null) return null;
    final year = int.parse(yearText);
    final month = int.parse(monthText);
    final day = int.parse(dayText);
    if (month < 1 || month > 12 || day < 1 || day > 31) return null;
    final date = DateTime.utc(year, month, day);
    if (date.year != year || date.month != month || date.day != day) {
      return null;
    }
    return date;
  }

  static const _englishMonths = [
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
  ];

  static const _frenchMonths = [
    'janvier',
    'février',
    'mars',
    'avril',
    'mai',
    'juin',
    'juillet',
    'août',
    'septembre',
    'octobre',
    'novembre',
    'décembre',
  ];

  static const _arabicMonths = [
    'يناير',
    'فبراير',
    'مارس',
    'أبريل',
    'مايو',
    'يونيو',
    'يوليو',
    'أغسطس',
    'سبتمبر',
    'أكتوبر',
    'نوفمبر',
    'ديسمبر',
  ];

  static String _toArabicDigits(String value) {
    const western = '0123456789';
    const eastern = '٠١٢٣٤٥٦٧٨٩';
    return value.split('').map((character) {
      final index = western.indexOf(character);
      return index == -1 ? character : eastern[index];
    }).join();
  }
}
