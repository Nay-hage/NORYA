import 'package:material_ui/material_ui.dart';

abstract final class AppTokens {
  static const double space4 = 4;
  static const double space8 = 8;
  static const double space12 = 12;
  static const double space16 = 16;
  static const double space20 = 20;
  static const double space24 = 24;
  static const double space32 = 32;
  static const double space48 = 48;
  static const double space64 = 64;

  static const double radiusControl = 14;
  static const double radiusCard = 20;
  static const double radiusFeature = 28;

  static const double compactBreakpoint = 600;
  static const double expandedBreakpoint = 900;
  static const double readingWidth = 760;
  static const double featureWidth = 960;
  static const double wideWidth = 1160;

  static const Duration motionFast = Duration(milliseconds: 120);
  static const Duration motionStandard = Duration(milliseconds: 200);
  static const Duration motionEmphasized = Duration(milliseconds: 280);

  static EdgeInsets pagePadding(double width) {
    if (width >= expandedBreakpoint) {
      return const EdgeInsets.all(space48);
    }
    if (width >= compactBreakpoint) {
      return const EdgeInsets.all(space32);
    }
    return const EdgeInsets.fromLTRB(space20, space20, space20, space32);
  }
}

@immutable
class NoryaPalette extends ThemeExtension<NoryaPalette> {
  const NoryaPalette({
    required this.canvas,
    required this.surfaceSubtle,
    required this.inkMuted,
    required this.success,
    required this.successContainer,
    required this.onSuccessContainer,
    required this.warning,
    required this.warningContainer,
    required this.onWarningContainer,
    required this.info,
    required this.infoContainer,
    required this.onInfoContainer,
    required this.halo,
    required this.navigation,
    required this.onNavigation,
    required this.navigationSelected,
  });

  final Color canvas;
  final Color surfaceSubtle;
  final Color inkMuted;
  final Color success;
  final Color successContainer;
  final Color onSuccessContainer;
  final Color warning;
  final Color warningContainer;
  final Color onWarningContainer;
  final Color info;
  final Color infoContainer;
  final Color onInfoContainer;
  final Color halo;
  final Color navigation;
  final Color onNavigation;
  final Color navigationSelected;

  static const light = NoryaPalette(
    canvas: Color(0xFFF6F8F7),
    surfaceSubtle: Color(0xFFEDF4F2),
    inkMuted: Color(0xFF516361),
    success: Color(0xFF16784F),
    successContainer: Color(0xFFD8F5E6),
    onSuccessContainer: Color(0xFF063B29),
    warning: Color(0xFF8A4B00),
    warningContainer: Color(0xFFFFE9C4),
    onWarningContainer: Color(0xFF432200),
    info: Color(0xFF1B64B0),
    infoContainer: Color(0xFFDCEBFF),
    onInfoContainer: Color(0xFF0C3159),
    halo: Color(0xFF67D5CB),
    navigation: Color(0xFF0B2726),
    onNavigation: Color(0xFFEFFFFC),
    navigationSelected: Color(0xFF164944),
  );

  static const dark = NoryaPalette(
    canvas: Color(0xFF071513),
    surfaceSubtle: Color(0xFF16312D),
    inkMuted: Color(0xFFB8CCC8),
    success: Color(0xFF6BD9A5),
    successContainer: Color(0xFF114332),
    onSuccessContainer: Color(0xFFB9F7D4),
    warning: Color(0xFFFFC46B),
    warningContainer: Color(0xFF4B3208),
    onWarningContainer: Color(0xFFFFE2B3),
    info: Color(0xFF9ACBFF),
    infoContainer: Color(0xFF173C62),
    onInfoContainer: Color(0xFFDCEBFF),
    halo: Color(0xFF54CEC4),
    navigation: Color(0xFF061D1B),
    onNavigation: Color(0xFFEFFFFC),
    navigationSelected: Color(0xFF18534E),
  );

  @override
  NoryaPalette copyWith({
    Color? canvas,
    Color? surfaceSubtle,
    Color? inkMuted,
    Color? success,
    Color? successContainer,
    Color? onSuccessContainer,
    Color? warning,
    Color? warningContainer,
    Color? onWarningContainer,
    Color? info,
    Color? infoContainer,
    Color? onInfoContainer,
    Color? halo,
    Color? navigation,
    Color? onNavigation,
    Color? navigationSelected,
  }) {
    return NoryaPalette(
      canvas: canvas ?? this.canvas,
      surfaceSubtle: surfaceSubtle ?? this.surfaceSubtle,
      inkMuted: inkMuted ?? this.inkMuted,
      success: success ?? this.success,
      successContainer: successContainer ?? this.successContainer,
      onSuccessContainer: onSuccessContainer ?? this.onSuccessContainer,
      warning: warning ?? this.warning,
      warningContainer: warningContainer ?? this.warningContainer,
      onWarningContainer: onWarningContainer ?? this.onWarningContainer,
      info: info ?? this.info,
      infoContainer: infoContainer ?? this.infoContainer,
      onInfoContainer: onInfoContainer ?? this.onInfoContainer,
      halo: halo ?? this.halo,
      navigation: navigation ?? this.navigation,
      onNavigation: onNavigation ?? this.onNavigation,
      navigationSelected: navigationSelected ?? this.navigationSelected,
    );
  }

  @override
  NoryaPalette lerp(covariant NoryaPalette? other, double t) {
    if (other == null) return this;
    return NoryaPalette(
      canvas: Color.lerp(canvas, other.canvas, t)!,
      surfaceSubtle: Color.lerp(surfaceSubtle, other.surfaceSubtle, t)!,
      inkMuted: Color.lerp(inkMuted, other.inkMuted, t)!,
      success: Color.lerp(success, other.success, t)!,
      successContainer: Color.lerp(
        successContainer,
        other.successContainer,
        t,
      )!,
      onSuccessContainer: Color.lerp(
        onSuccessContainer,
        other.onSuccessContainer,
        t,
      )!,
      warning: Color.lerp(warning, other.warning, t)!,
      warningContainer: Color.lerp(
        warningContainer,
        other.warningContainer,
        t,
      )!,
      onWarningContainer: Color.lerp(
        onWarningContainer,
        other.onWarningContainer,
        t,
      )!,
      info: Color.lerp(info, other.info, t)!,
      infoContainer: Color.lerp(infoContainer, other.infoContainer, t)!,
      onInfoContainer: Color.lerp(onInfoContainer, other.onInfoContainer, t)!,
      halo: Color.lerp(halo, other.halo, t)!,
      navigation: Color.lerp(navigation, other.navigation, t)!,
      onNavigation: Color.lerp(onNavigation, other.onNavigation, t)!,
      navigationSelected: Color.lerp(
        navigationSelected,
        other.navigationSelected,
        t,
      )!,
    );
  }
}

extension NoryaThemeContext on BuildContext {
  NoryaPalette get norya {
    final theme = Theme.of(this);
    return theme.extension<NoryaPalette>() ??
        (theme.brightness == Brightness.dark
            ? NoryaPalette.dark
            : NoryaPalette.light);
  }
}
