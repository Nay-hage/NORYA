import 'package:material_ui/material_ui.dart';

import '../theme/app_tokens.dart';
import '../theme/norya_motion.dart';

class AuroraBackground extends StatelessWidget {
  const AuroraBackground({required this.child, super.key});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final palette = context.norya;
    return ColoredBox(
      color: palette.canvas,
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: AlignmentDirectional.topStart,
            end: AlignmentDirectional.bottomEnd,
            colors: [
              theme.colorScheme.primaryContainer.withValues(
                alpha: theme.brightness == Brightness.dark ? 0.20 : 0.46,
              ),
              palette.canvas,
              palette.canvas,
            ],
            stops: const [0, 0.34, 1],
          ),
        ),
        child: child,
      ),
    );
  }
}

class NoryaPage extends StatelessWidget {
  const NoryaPage({
    required this.child,
    this.maxWidth = AppTokens.featureWidth,
    this.scrollable = true,
    super.key,
  });

  final Widget child;
  final double maxWidth;
  final bool scrollable;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final content = Center(
          child: ConstrainedBox(
            constraints: BoxConstraints(maxWidth: maxWidth),
            child: child,
          ),
        );
        if (!scrollable) return content;
        return SingleChildScrollView(
          padding: AppTokens.pagePadding(constraints.maxWidth),
          child: content,
        );
      },
    );
  }
}

class NoryaPanel extends StatelessWidget {
  const NoryaPanel({
    required this.child,
    this.padding = const EdgeInsets.all(AppTokens.space20),
    this.emphasis = false,
    this.semanticLabel,
    super.key,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final bool emphasis;
  final String? semanticLabel;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final panel = AnimatedContainer(
      duration: NoryaMotion.standard(context),
      curve: Curves.easeOutCubic,
      padding: padding,
      decoration: BoxDecoration(
        color: emphasis
            ? theme.colorScheme.primaryContainer.withValues(alpha: 0.58)
            : theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(
          emphasis ? AppTokens.radiusFeature : AppTokens.radiusCard,
        ),
        border: Border.all(
          color: emphasis
              ? theme.colorScheme.primary.withValues(alpha: 0.45)
              : theme.colorScheme.outlineVariant,
          width: MediaQuery.highContrastOf(context) ? 2 : 1,
        ),
        boxShadow: theme.brightness == Brightness.light
            ? [
                BoxShadow(
                  color: theme.colorScheme.shadow.withValues(alpha: 0.07),
                  blurRadius: 28,
                  offset: const Offset(0, 12),
                ),
              ]
            : null,
      ),
      child: Material(type: MaterialType.transparency, child: child),
    );
    if (semanticLabel == null) return panel;
    return Semantics(container: true, label: semanticLabel, child: panel);
  }
}

class NoryaHero extends StatelessWidget {
  const NoryaHero({
    required this.icon,
    required this.title,
    required this.description,
    this.eyebrow,
    this.trailing,
    super.key,
  });

  final IconData icon;
  final String title;
  final String description;
  final String? eyebrow;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return NoryaPanel(
      emphasis: true,
      padding: const EdgeInsets.all(AppTokens.space24),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final compact = constraints.maxWidth < 620;
          final titleBlock = Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (eyebrow != null) ...[
                Text(
                  eyebrow!,
                  style: theme.textTheme.labelMedium?.copyWith(
                    color: theme.colorScheme.primary,
                    fontWeight: FontWeight.w800,
                    letterSpacing: 0.7,
                  ),
                ),
                const SizedBox(height: AppTokens.space8),
              ],
              Semantics(
                header: true,
                child: Text(title, style: theme.textTheme.displaySmall),
              ),
              const SizedBox(height: AppTokens.space12),
              Text(
                description,
                style: theme.textTheme.bodyLarge?.copyWith(
                  color: context.norya.inkMuted,
                ),
              ),
            ],
          );
          final iconWidget = Container(
            width: 58,
            height: 58,
            decoration: BoxDecoration(
              color: theme.colorScheme.primary,
              borderRadius: BorderRadius.circular(18),
              boxShadow: [
                BoxShadow(
                  color: context.norya.halo.withValues(alpha: 0.28),
                  blurRadius: 0,
                  spreadRadius: 8,
                ),
              ],
            ),
            child: Icon(icon, color: theme.colorScheme.onPrimary, size: 30),
          );
          if (compact) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                iconWidget,
                const SizedBox(height: AppTokens.space24),
                titleBlock,
                if (trailing != null) ...[
                  const SizedBox(height: AppTokens.space24),
                  trailing!,
                ],
              ],
            );
          }
          return Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              iconWidget,
              const SizedBox(width: AppTokens.space24),
              Expanded(child: titleBlock),
              if (trailing != null) ...[
                const SizedBox(width: AppTokens.space24),
                trailing!,
              ],
            ],
          );
        },
      ),
    );
  }
}

class NoryaSectionHeader extends StatelessWidget {
  const NoryaSectionHeader({
    required this.title,
    this.description,
    this.trailing,
    super.key,
  });

  final String title;
  final String? description;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                header: true,
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
              ),
              if (description != null) ...[
                const SizedBox(height: AppTokens.space4),
                Text(
                  description!,
                  style: Theme.of(context).textTheme.bodyMedium
                      ?.copyWith(color: context.norya.inkMuted),
                ),
              ],
            ],
          ),
        ),
        if (trailing != null) ...[
          const SizedBox(width: AppTokens.space16),
          trailing!,
        ],
      ],
    );
  }
}

class NoryaStatusPill extends StatelessWidget {
  const NoryaStatusPill({
    required this.label,
    required this.icon,
    this.active = false,
    this.error = false,
    super.key,
  });

  final String label;
  final IconData icon;
  final bool active;
  final bool error;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final background = error
        ? theme.colorScheme.errorContainer
        : active
        ? theme.colorScheme.primaryContainer
        : context.norya.surfaceSubtle;
    final foreground = error
        ? theme.colorScheme.onErrorContainer
        : active
        ? theme.colorScheme.onPrimaryContainer
        : theme.colorScheme.onSurfaceVariant;
    return Semantics(
      label: label,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: background,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: foreground.withValues(alpha: 0.28)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 18, color: foreground),
            const SizedBox(width: AppTokens.space8),
            Flexible(
              child: Text(
                label,
                style: theme.textTheme.labelMedium?.copyWith(
                  color: foreground,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class NoryaSettingsGroup extends StatelessWidget {
  const NoryaSettingsGroup({
    required this.icon,
    required this.title,
    required this.children,
    this.description,
    super.key,
  });

  final IconData icon;
  final String title;
  final String? description;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return NoryaPanel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  color: theme.colorScheme.primaryContainer,
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Icon(icon, color: theme.colorScheme.primary),
              ),
              const SizedBox(width: AppTokens.space16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: theme.textTheme.titleLarge),
                    if (description != null) ...[
                      const SizedBox(height: AppTokens.space4),
                      Text(
                        description!,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          color: context.norya.inkMuted,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: AppTokens.space20),
          ...children,
        ],
      ),
    );
  }
}
