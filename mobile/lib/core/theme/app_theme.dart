import 'package:material_ui/material_ui.dart';

import 'app_tokens.dart';

abstract final class AppTheme {
  static ThemeData light({required Locale locale, bool highContrast = false}) {
    return _build(
      locale: locale,
      brightness: Brightness.light,
      highContrast: highContrast,
    );
  }

  static ThemeData dark({required Locale locale, bool highContrast = false}) {
    return _build(
      locale: locale,
      brightness: Brightness.dark,
      highContrast: highContrast,
    );
  }

  static ThemeData _build({
    required Locale locale,
    required Brightness brightness,
    required bool highContrast,
  }) {
    final isDark = brightness == Brightness.dark;
    final basePalette = isDark ? NoryaPalette.dark : NoryaPalette.light;
    final palette = highContrast
        ? basePalette.copyWith(
            canvas: isDark ? const Color(0xFF000B0A) : Colors.white,
            surfaceSubtle: isDark
                ? const Color(0xFF102B27)
                : const Color(0xFFE7F0EE),
            inkMuted: isDark
                ? const Color(0xFFD7E5E2)
                : const Color(0xFF334542),
            navigation: isDark ? Colors.black : const Color(0xFF001F1D),
          )
        : basePalette;
    final scheme = _scheme(brightness, highContrast);
    final fontFamily = locale.languageCode == 'ar'
        ? 'NotoSansArabic'
        : 'AtkinsonHyperlegibleNext';
    final base = ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      fontFamily: fontFamily,
      scaffoldBackgroundColor: palette.canvas,
      visualDensity: VisualDensity.standard,
      extensions: [palette],
    );
    final textTheme = _textTheme(base.textTheme, scheme, fontFamily);
    final outlineWidth = highContrast ? 2.0 : 1.0;

    return base.copyWith(
      textTheme: textTheme,
      primaryTextTheme: textTheme,
      focusColor: scheme.primary,
      splashFactory: InkSparkle.splashFactory,
      appBarTheme: AppBarTheme(
        centerTitle: false,
        scrolledUnderElevation: 0,
        elevation: 0,
        backgroundColor: palette.canvas,
        foregroundColor: scheme.onSurface,
        surfaceTintColor: Colors.transparent,
        titleTextStyle: textTheme.titleLarge?.copyWith(
          color: scheme.onSurface,
          fontWeight: FontWeight.w700,
        ),
      ),
      cardTheme: CardThemeData(
        elevation: 0,
        margin: EdgeInsets.zero,
        color: scheme.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusCard),
          side: BorderSide(color: scheme.outlineVariant, width: outlineWidth),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 56)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 24, vertical: 16),
          ),
          textStyle: WidgetStatePropertyAll(
            textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
          ),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppTokens.radiusControl),
            ),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 56)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 24, vertical: 16),
          ),
          textStyle: WidgetStatePropertyAll(
            textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
          ),
          side: WidgetStatePropertyAll(
            BorderSide(color: scheme.outline, width: outlineWidth),
          ),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppTokens.radiusControl),
            ),
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          textStyle: WidgetStatePropertyAll(
            textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
        ),
      ),
      iconButtonTheme: const IconButtonThemeData(
        style: ButtonStyle(minimumSize: WidgetStatePropertyAll(Size(48, 48))),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: scheme.surface,
        contentPadding: const EdgeInsets.all(18),
        labelStyle: TextStyle(color: scheme.onSurfaceVariant),
        helperStyle: TextStyle(color: palette.inkMuted, height: 1.35),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          borderSide: BorderSide(color: scheme.outline, width: outlineWidth),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          borderSide: BorderSide(color: scheme.outline, width: outlineWidth),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          borderSide: BorderSide(color: scheme.primary, width: 3),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        height: 82,
        elevation: 0,
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        indicatorColor: scheme.primaryContainer,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          return textTheme.labelSmall?.copyWith(
            color: states.contains(WidgetState.selected)
                ? scheme.primary
                : scheme.onSurfaceVariant,
            fontWeight: states.contains(WidgetState.selected)
                ? FontWeight.w800
                : FontWeight.w600,
          );
        }),
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: palette.navigation,
        indicatorColor: palette.navigationSelected,
        selectedIconTheme: IconThemeData(color: palette.onNavigation),
        unselectedIconTheme: IconThemeData(
          color: palette.onNavigation.withValues(alpha: 0.72),
        ),
        selectedLabelTextStyle: textTheme.labelMedium?.copyWith(
          color: palette.onNavigation,
          fontWeight: FontWeight.w800,
        ),
        unselectedLabelTextStyle: textTheme.labelMedium?.copyWith(
          color: palette.onNavigation.withValues(alpha: 0.72),
        ),
        useIndicator: true,
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(72, 52)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          ),
          side: WidgetStatePropertyAll(
            BorderSide(color: scheme.outline, width: outlineWidth),
          ),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppTokens.radiusControl),
            ),
          ),
        ),
      ),
      switchTheme: SwitchThemeData(
        trackOutlineWidth: WidgetStatePropertyAll(outlineWidth),
        thumbColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected)
              ? scheme.onPrimary
              : scheme.outline,
        ),
        trackColor: WidgetStateProperty.resolveWith(
          (states) => states.contains(WidgetState.selected)
              ? scheme.primary
              : scheme.surfaceContainerHighest,
        ),
      ),
      chipTheme: base.chipTheme.copyWith(
        backgroundColor: palette.surfaceSubtle,
        selectedColor: scheme.primaryContainer,
        side: BorderSide(color: scheme.outlineVariant, width: outlineWidth),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
        labelStyle: textTheme.labelMedium,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      ),
      dividerTheme: DividerThemeData(
        color: scheme.outlineVariant,
        thickness: 1,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppTokens.radiusFeature),
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        showDragHandle: true,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(
            top: Radius.circular(AppTokens.radiusFeature),
          ),
        ),
      ),
    );
  }

  static ColorScheme _scheme(Brightness brightness, bool highContrast) {
    final isDark = brightness == Brightness.dark;
    if (isDark) {
      return ColorScheme(
        brightness: brightness,
        primary: highContrast
            ? const Color(0xFF9EFFF4)
            : const Color(0xFF82E4DA),
        onPrimary: const Color(0xFF002F2C),
        primaryContainer: const Color(0xFF164944),
        onPrimaryContainer: const Color(0xFFC4FFF8),
        secondary: const Color(0xFFA9C7E8),
        onSecondary: const Color(0xFF0D2F4C),
        secondaryContainer: const Color(0xFF254661),
        onSecondaryContainer: const Color(0xFFD8EAFF),
        tertiary: const Color(0xFF6BD9A5),
        onTertiary: const Color(0xFF003923),
        tertiaryContainer: const Color(0xFF114332),
        onTertiaryContainer: const Color(0xFFB9F7D4),
        error: const Color(0xFFFFB4AB),
        onError: const Color(0xFF690005),
        errorContainer: const Color(0xFF93000A),
        onErrorContainer: const Color(0xFFFFDAD6),
        surface: const Color(0xFF0E2421),
        onSurface: const Color(0xFFF3FAF8),
        onSurfaceVariant: highContrast
            ? const Color(0xFFE3EFEC)
            : const Color(0xFFB8CCC8),
        outline: highContrast
            ? const Color(0xFFB7CAC6)
            : const Color(0xFF78908B),
        outlineVariant: highContrast
            ? const Color(0xFF78908B)
            : const Color(0xFF3E5A55),
        shadow: Colors.black,
        scrim: Colors.black,
        inverseSurface: const Color(0xFFE0F0ED),
        onInverseSurface: const Color(0xFF18302D),
        inversePrimary: const Color(0xFF006A66),
        surfaceTint: Colors.transparent,
      );
    }
    return ColorScheme(
      brightness: brightness,
      primary: highContrast ? const Color(0xFF004C49) : const Color(0xFF006A66),
      onPrimary: Colors.white,
      primaryContainer: const Color(0xFFD5F3EF),
      onPrimaryContainer: const Color(0xFF003735),
      secondary: const Color(0xFF385A7A),
      onSecondary: Colors.white,
      secondaryContainer: const Color(0xFFDDEAF6),
      onSecondaryContainer: const Color(0xFF102E49),
      tertiary: const Color(0xFF16784F),
      onTertiary: Colors.white,
      tertiaryContainer: const Color(0xFFD8F5E6),
      onTertiaryContainer: const Color(0xFF063B29),
      error: const Color(0xFFB42318),
      onError: Colors.white,
      errorContainer: const Color(0xFFFFDAD6),
      onErrorContainer: const Color(0xFF410002),
      surface: Colors.white,
      onSurface: const Color(0xFF10201F),
      onSurfaceVariant: highContrast
          ? const Color(0xFF273B38)
          : const Color(0xFF516361),
      outline: highContrast ? const Color(0xFF2A3A38) : const Color(0xFF83918E),
      outlineVariant: highContrast
          ? const Color(0xFF64736F)
          : const Color(0xFFCED9D6),
      shadow: const Color(0xFF10201F),
      scrim: Colors.black,
      inverseSurface: const Color(0xFF203532),
      onInverseSurface: const Color(0xFFEAF5F2),
      inversePrimary: const Color(0xFF82E4DA),
      surfaceTint: Colors.transparent,
    );
  }

  static TextTheme _textTheme(
    TextTheme base,
    ColorScheme scheme,
    String fontFamily,
  ) {
    TextStyle? style(
      TextStyle? source, {
      double? size,
      double? height,
      FontWeight? weight,
      Color? color,
      double? letterSpacing,
    }) {
      return source?.copyWith(
        fontFamily: fontFamily,
        fontSize: size,
        height: height,
        fontWeight: weight,
        color: color ?? scheme.onSurface,
        letterSpacing: letterSpacing,
      );
    }

    return base.copyWith(
      displayLarge: style(
        base.displayLarge,
        size: 48,
        height: 1.08,
        weight: FontWeight.w800,
        letterSpacing: -1.1,
      ),
      displayMedium: style(
        base.displayMedium,
        size: 40,
        height: 1.1,
        weight: FontWeight.w800,
        letterSpacing: -0.8,
      ),
      displaySmall: style(
        base.displaySmall,
        size: 34,
        height: 1.12,
        weight: FontWeight.w800,
        letterSpacing: -0.5,
      ),
      headlineLarge: style(
        base.headlineLarge,
        size: 30,
        height: 1.18,
        weight: FontWeight.w800,
      ),
      headlineMedium: style(
        base.headlineMedium,
        size: 26,
        height: 1.22,
        weight: FontWeight.w700,
      ),
      headlineSmall: style(
        base.headlineSmall,
        size: 22,
        height: 1.28,
        weight: FontWeight.w700,
      ),
      titleLarge: style(
        base.titleLarge,
        size: 20,
        height: 1.3,
        weight: FontWeight.w700,
      ),
      titleMedium: style(
        base.titleMedium,
        size: 17,
        height: 1.35,
        weight: FontWeight.w600,
      ),
      titleSmall: style(
        base.titleSmall,
        size: 15,
        height: 1.35,
        weight: FontWeight.w600,
      ),
      bodyLarge: style(base.bodyLarge, size: 17, height: 1.52),
      bodyMedium: style(base.bodyMedium, size: 15, height: 1.5),
      bodySmall: style(
        base.bodySmall,
        size: 13,
        height: 1.45,
        color: scheme.onSurfaceVariant,
      ),
      labelLarge: style(
        base.labelLarge,
        size: 16,
        height: 1.25,
        weight: FontWeight.w700,
      ),
      labelMedium: style(
        base.labelMedium,
        size: 14,
        height: 1.25,
        weight: FontWeight.w600,
      ),
      labelSmall: style(
        base.labelSmall,
        size: 12,
        height: 1.2,
        weight: FontWeight.w600,
      ),
    );
  }
}
