import 'package:material_ui/material_ui.dart';

import 'app_tokens.dart';

abstract final class NoryaMotion {
  static bool reduceMotion(BuildContext context) {
    final media = MediaQuery.maybeOf(context);
    return media?.disableAnimations == true ||
        media?.accessibleNavigation == true;
  }

  static Duration fast(BuildContext context) =>
      reduceMotion(context) ? Duration.zero : AppTokens.motionFast;

  static Duration standard(BuildContext context) =>
      reduceMotion(context) ? Duration.zero : AppTokens.motionStandard;

  static Duration emphasized(BuildContext context) =>
      reduceMotion(context) ? Duration.zero : AppTokens.motionEmphasized;
}
