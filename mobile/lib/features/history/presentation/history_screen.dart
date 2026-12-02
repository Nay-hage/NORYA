import 'package:material_ui/material_ui.dart';

import '../../../app/app_controller.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/aurora_ui.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../domain/history_entry.dart';

enum _HistoryFilter { all, uncertain }

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({required this.controller, super.key});

  final AppController controller;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  final _searchController = TextEditingController();
  _HistoryFilter _filter = _HistoryFilter.all;

  @override
  void initState() {
    super.initState();
    _searchController.addListener(_refresh);
  }

  @override
  void dispose() {
    _searchController
      ..removeListener(_refresh)
      ..dispose();
    super.dispose();
  }

  void _refresh() => setState(() {});

  Future<void> _confirmClear(BuildContext context) async {
    final l10n = AppLocalizations.of(context);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        icon: const Icon(Icons.delete_outline_rounded),
        title: Text(l10n.clearHistoryConfirmTitle),
        content: Text(l10n.clearHistoryConfirmBody),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l10n.cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(l10n.clear),
          ),
        ],
      ),
    );
    if (confirmed == true) await widget.controller.clearHistory();
  }

  List<HistoryEntry> get _filteredEntries {
    final query = _searchController.text.trim().toLowerCase();
    return widget.controller.history
        .where((entry) {
          if (_filter == _HistoryFilter.uncertain && !entry.uncertain) {
            return false;
          }
          if (query.isEmpty) return true;
          return entry.question.toLowerCase().contains(query) ||
              entry.answer.toLowerCase().contains(query);
        })
        .toList(growable: false);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final allEntries = widget.controller.history;
    if (allEntries.isEmpty) return _EmptyHistory(l10n: l10n);
    final entries = _filteredEntries;
    final groups = _groupEntries(entries, l10n);

    return LayoutBuilder(
      builder: (context, constraints) => Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: AppTokens.readingWidth),
          child: Padding(
            padding: AppTokens.pagePadding(constraints.maxWidth),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                NoryaSectionHeader(
                  title: l10n.historyTitle,
                  description: l10n.historyItems(allEntries.length),
                  trailing: IconButton(
                    tooltip: l10n.clearHistory,
                    onPressed: () => _confirmClear(context),
                    icon: const Icon(Icons.delete_outline_rounded),
                  ),
                ),
                const SizedBox(height: AppTokens.space20),
                TextField(
                  key: const Key('historySearchField'),
                  controller: _searchController,
                  textInputAction: TextInputAction.search,
                  decoration: InputDecoration(
                    labelText: l10n.searchHistory,
                    hintText: l10n.searchHistoryHint,
                    prefixIcon: const Icon(Icons.search_rounded),
                    suffixIcon: _searchController.text.isEmpty
                        ? null
                        : IconButton(
                            tooltip: l10n.clear,
                            onPressed: _searchController.clear,
                            icon: const Icon(Icons.close_rounded),
                          ),
                  ),
                ),
                const SizedBox(height: AppTokens.space12),
                Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: SegmentedButton<_HistoryFilter>(
                    key: const Key('historyFilter'),
                    segments: [
                      ButtonSegment(
                        value: _HistoryFilter.all,
                        icon: const Icon(Icons.list_alt_rounded),
                        label: Text(l10n.allHistory),
                      ),
                      ButtonSegment(
                        value: _HistoryFilter.uncertain,
                        icon: const Icon(Icons.warning_amber_rounded),
                        label: Text(l10n.uncertainHistory),
                      ),
                    ],
                    selected: {_filter},
                    onSelectionChanged: (selection) {
                      setState(() => _filter = selection.first);
                    },
                  ),
                ),
                const SizedBox(height: AppTokens.space20),
                Expanded(
                  child: entries.isEmpty
                      ? _NoMatches(message: l10n.noHistoryMatches)
                      : ListView.builder(
                          itemCount: groups.length,
                          itemBuilder: (context, index) {
                            final group = groups[index];
                            return Padding(
                              padding: EdgeInsets.only(
                                bottom: index == groups.length - 1
                                    ? 0
                                    : AppTokens.space24,
                              ),
                              child: _HistoryGroup(group: group),
                            );
                          },
                        ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  List<_HistoryGroupData> _groupEntries(
    List<HistoryEntry> entries,
    AppLocalizations l10n,
  ) {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final yesterday = today.subtract(const Duration(days: 1));
    final todayEntries = <HistoryEntry>[];
    final yesterdayEntries = <HistoryEntry>[];
    final earlierEntries = <HistoryEntry>[];
    for (final entry in entries) {
      final local = entry.createdAt.toLocal();
      final date = DateTime(local.year, local.month, local.day);
      if (date == today) {
        todayEntries.add(entry);
      } else if (date == yesterday) {
        yesterdayEntries.add(entry);
      } else {
        earlierEntries.add(entry);
      }
    }
    return [
      if (todayEntries.isNotEmpty)
        _HistoryGroupData(l10n.historyToday, todayEntries),
      if (yesterdayEntries.isNotEmpty)
        _HistoryGroupData(l10n.historyYesterday, yesterdayEntries),
      if (earlierEntries.isNotEmpty)
        _HistoryGroupData(l10n.historyEarlier, earlierEntries),
    ];
  }
}

class _HistoryGroupData {
  const _HistoryGroupData(this.label, this.entries);

  final String label;
  final List<HistoryEntry> entries;
}

class _HistoryGroup extends StatelessWidget {
  const _HistoryGroup({required this.group});

  final _HistoryGroupData group;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Text(
            group.label,
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ),
        const SizedBox(height: AppTokens.space12),
        for (var index = 0; index < group.entries.length; index++) ...[
          _HistoryCard(entry: group.entries[index]),
          if (index != group.entries.length - 1)
            const SizedBox(height: AppTokens.space12),
        ],
      ],
    );
  }
}

class _HistoryCard extends StatelessWidget {
  const _HistoryCard({required this.entry});

  final HistoryEntry entry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final materialL10n = MaterialLocalizations.of(context);
    final localTime = entry.createdAt.toLocal();
    return NoryaPanel(
      padding: EdgeInsets.zero,
      child: ExpansionTile(
        leading: CircleAvatar(
          backgroundColor: Theme.of(context).colorScheme.primaryContainer,
          foregroundColor: Theme.of(context).colorScheme.onPrimaryContainer,
          child: Text(entry.language.toUpperCase()),
        ),
        title: Text(
          entry.question,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          textDirection: entry.language == 'ar'
              ? TextDirection.rtl
              : TextDirection.ltr,
          style: const TextStyle(fontWeight: FontWeight.w700),
        ),
        subtitle: Text(
          '${materialL10n.formatMediumDate(localTime)} · '
          '${materialL10n.formatTimeOfDay(TimeOfDay.fromDateTime(localTime))}',
        ),
        trailing: entry.uncertain
            ? Tooltip(
                message: l10n.uncertain,
                child: Icon(
                  Icons.warning_amber_rounded,
                  color: context.norya.warning,
                ),
              )
            : null,
        childrenPadding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Divider(),
          SelectionArea(
            child: Text(
              entry.answer,
              textDirection: entry.language == 'ar'
                  ? TextDirection.rtl
                  : TextDirection.ltr,
              style: Theme.of(context).textTheme.bodyLarge,
            ),
          ),
          if (entry.evidence.isNotEmpty) ...[
            const SizedBox(height: AppTokens.space12),
            Text(
              '${l10n.evidence}: '
              '${entry.evidence.map((item) => item.frameId).join(', ')}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ],
      ),
    );
  }
}

class _EmptyHistory extends StatelessWidget {
  const _EmptyHistory({required this.l10n});

  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppTokens.space32),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: NoryaPanel(
            emphasis: true,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.history_toggle_off_rounded,
                  size: 64,
                  color: Theme.of(context).colorScheme.primary,
                ),
                const SizedBox(height: AppTokens.space20),
                Text(
                  l10n.historyEmpty,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: AppTokens.space8),
                Text(
                  l10n.historyEmptyDescription,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _NoMatches extends StatelessWidget {
  const _NoMatches({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: NoryaPanel(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.search_off_rounded,
              size: 48,
              color: Theme.of(context).colorScheme.primary,
            ),
            const SizedBox(height: AppTokens.space12),
            Text(message, textAlign: TextAlign.center),
          ],
        ),
      ),
    );
  }
}
