import 'package:material_ui/material_ui.dart';

import '../../../app/app_controller.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../core/widgets/status_banner.dart';
import '../../../l10n/generated/app_localizations.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({
    required this.controller,
    required this.onNavigate,
    required this.onOpenHistory,
    super.key,
  });

  final AppController controller;
  final ValueChanged<int> onNavigate;
  final VoidCallback onOpenHistory;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return NoryaPage(
      maxWidth: AppTokens.wideWidth,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          NoryaHero(
            icon: Icons.auto_awesome_rounded,
            eyebrow: l10n.appSubtitle,
            title: l10n.homeHeadline,
            description: l10n.homeDescription,
            trailing: controller.hasBackendAddress
                ? NoryaStatusPill(
                    label: l10n.backendConfigured,
                    icon: Icons.cloud_done_outlined,
                    active: true,
                  )
                : null,
          ),
          const SizedBox(height: AppTokens.space24),
          if (!controller.hasBackendAddress) ...[
            StatusBanner(
              kind: StatusBannerKind.warning,
              message:
                  '${l10n.backendNotConfigured}. ${l10n.configureInSettings}',
            ),
            const SizedBox(height: AppTokens.space24),
          ],
          NoryaSectionHeader(title: l10n.quickActions),
          const SizedBox(height: AppTokens.space16),
          LayoutBuilder(
            builder: (context, constraints) {
              final actions = [
                _ActionCard(
                  icon: Icons.auto_awesome_rounded,
                  title: l10n.askAboutMemories,
                  description: l10n.askAboutMemoriesDescription,
                  onPressed: () => onNavigate(2),
                  featured: true,
                ),
                _ActionCard(
                  icon: Icons.videocam_rounded,
                  title: l10n.openLiveCamera,
                  description: l10n.openLiveCameraDescription,
                  onPressed: () => onNavigate(1),
                ),
                _ActionCard(
                  icon: Icons.hearing_rounded,
                  title: l10n.handsFreeNavigation,
                  description: l10n.handsFreeAssistantDescription,
                  onPressed: () => onNavigate(3),
                ),
              ];
              if (constraints.maxWidth < 720) {
                return Column(
                  children: [
                    for (var index = 0; index < actions.length; index++) ...[
                      actions[index],
                      if (index != actions.length - 1)
                        const SizedBox(height: AppTokens.space16),
                    ],
                  ],
                );
              }
              return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (var index = 0; index < actions.length; index++) ...[
                    Expanded(child: actions[index]),
                    if (index != actions.length - 1)
                      const SizedBox(width: AppTokens.space16),
                  ],
                ],
              );
            },
          ),
          const SizedBox(height: AppTokens.space32),
          _RecentActivityCard(
            count: controller.history.length,
            title: l10n.recentActivity,
            emptyLabel: l10n.noRecentActivity,
            countLabel: l10n.historyItems(controller.history.length),
            actionLabel: l10n.history,
            onPressed: onOpenHistory,
          ),
        ],
      ),
    );
  }
}

class _ActionCard extends StatelessWidget {
  const _ActionCard({
    required this.icon,
    required this.title,
    required this.description,
    required this.onPressed,
    this.featured = false,
  });

  final IconData icon;
  final String title;
  final String description;
  final VoidCallback onPressed;
  final bool featured;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Semantics(
      button: true,
      label: '$title. $description',
      excludeSemantics: true,
      child: NoryaPanel(
        emphasis: featured,
        padding: EdgeInsets.zero,
        child: InkWell(
          onTap: onPressed,
          borderRadius: BorderRadius.circular(
            featured ? AppTokens.radiusFeature : AppTokens.radiusCard,
          ),
          child: Padding(
            padding: const EdgeInsets.all(AppTokens.space24),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  width: 52,
                  height: 52,
                  decoration: BoxDecoration(
                    color: featured
                        ? theme.colorScheme.primary
                        : theme.colorScheme.primaryContainer,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Icon(
                    icon,
                    color: featured
                        ? theme.colorScheme.onPrimary
                        : theme.colorScheme.primary,
                    size: 28,
                  ),
                ),
                const SizedBox(height: AppTokens.space20),
                Text(title, style: theme.textTheme.titleLarge),
                const SizedBox(height: AppTokens.space8),
                Text(
                  description,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: context.norya.inkMuted,
                  ),
                ),
                const SizedBox(height: AppTokens.space20),
                Align(
                  alignment: AlignmentDirectional.centerEnd,
                  child: Icon(
                    Icons.arrow_forward_rounded,
                    color: theme.colorScheme.primary,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _RecentActivityCard extends StatelessWidget {
  const _RecentActivityCard({
    required this.count,
    required this.title,
    required this.emptyLabel,
    required this.countLabel,
    required this.actionLabel,
    required this.onPressed,
  });

  final int count;
  final String title;
  final String emptyLabel;
  final String countLabel;
  final String actionLabel;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return NoryaPanel(
      child: Row(
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
              color: theme.colorScheme.secondaryContainer,
              borderRadius: BorderRadius.circular(16),
            ),
            child: Icon(
              Icons.history_rounded,
              color: theme.colorScheme.secondary,
            ),
          ),
          const SizedBox(width: AppTokens.space16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: theme.textTheme.titleLarge),
                const SizedBox(height: AppTokens.space4),
                Text(
                  count == 0 ? emptyLabel : countLabel,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: context.norya.inkMuted,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: AppTokens.space12),
          IconButton.filledTonal(
            tooltip: actionLabel,
            onPressed: onPressed,
            icon: const Icon(Icons.arrow_forward_rounded),
          ),
        ],
      ),
    );
  }
}
