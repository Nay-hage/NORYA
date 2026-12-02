import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';
import '../theme/norya_motion.dart';

enum StatusBannerKind { info, success, warning, error }

class StatusBanner extends StatelessWidget {
  const StatusBanner({required this.message, required this.kind, super.key});

  final String message;
  final StatusBannerKind kind;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final palette = context.norya;
    final (icon, background, foreground) = switch (kind) {
      StatusBannerKind.info => (
        Icons.info_outline,
        palette.infoContainer,
        palette.onInfoContainer,
      ),
      StatusBannerKind.success => (
        Icons.check_circle_outline,
        palette.successContainer,
        palette.onSuccessContainer,
      ),
      StatusBannerKind.warning => (
        Icons.warning_amber_rounded,
        palette.warningContainer,
        palette.onWarningContainer,
      ),
      StatusBannerKind.error => (
        Icons.error_outline,
        scheme.errorContainer,
        scheme.onErrorContainer,
      ),
    };

    return Semantics(
      liveRegion: true,
      container: true,
      child: AnimatedContainer(
        duration: NoryaMotion.standard(context),
        curve: Curves.easeOutCubic,
        decoration: BoxDecoration(
          color: background,
          borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          border: Border.all(
            color: foreground.withValues(alpha: 0.32),
            width: MediaQuery.highContrastOf(context) ? 2 : 1,
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, color: foreground),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  message,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: foreground,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
