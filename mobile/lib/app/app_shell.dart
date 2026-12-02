import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../core/voice/proactive_observation_speaker.dart';
import '../core/voice/voice_interaction_coordinator.dart';
import '../core/voice/wake_word_coordinator.dart';
import '../core/theme/app_tokens.dart';
import '../core/widgets/aurora_ui.dart';
import '../features/ask_ai/presentation/ask_ai_screen.dart';
import '../features/ask_ai/data/historical_ask_service.dart';
import '../features/hands_free/presentation/hands_free_assistant_controller.dart';
import '../features/hands_free/presentation/hands_free_assistant_screen.dart';
import '../features/history/presentation/history_screen.dart';
import '../features/home/presentation/home_screen.dart';
import '../features/live_camera/presentation/live_camera_screen.dart';
import '../features/live_camera/presentation/live_camera_view_model.dart';
import '../features/settings/presentation/settings_screen.dart';
import '../l10n/generated/app_localizations.dart';
import 'app_controller.dart';

class AppShell extends StatefulWidget {
  const AppShell({
    required this.controller,
    this.liveCameraController,
    this.voiceCoordinator,
    this.wakeWordCoordinator,
    super.key,
  });

  final AppController controller;
  final LiveCameraController? liveCameraController;
  final VoiceInteractionCoordinator? voiceCoordinator;
  final WakeWordCoordinator? wakeWordCoordinator;

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _selectedIndex = 0;
  late final VoiceInteractionCoordinator _voiceCoordinator;
  late final bool _ownsVoiceCoordinator;
  late final WakeWordCoordinator _wakeWordCoordinator;
  late final bool _ownsWakeWordCoordinator;
  late final LiveCameraController _liveCameraController;
  late final bool _ownsLiveCameraController;
  late final HistoricalAskService _historicalAskService;
  late final HandsFreeAssistantController _handsFreeController;
  late final ProactiveObservationSpeaker _proactiveObservationSpeaker;
  late String _languageCode;
  late bool _proactiveObservationsEnabled;

  @override
  void initState() {
    super.initState();
    _ownsVoiceCoordinator = widget.voiceCoordinator == null;
    _voiceCoordinator =
        widget.voiceCoordinator ?? VoiceInteractionCoordinator();
    _ownsWakeWordCoordinator = widget.wakeWordCoordinator == null;
    _wakeWordCoordinator =
        widget.wakeWordCoordinator ??
        WakeWordCoordinator(
          sessionGate: _voiceCoordinator.sessionGate,
          language: widget.controller.locale.languageCode,
          recognizer: _voiceCoordinator.recognizer,
          synthesizer: _voiceCoordinator.synthesizer,
          disposeAdapters: false,
        );
    _ownsLiveCameraController = widget.liveCameraController == null;
    _liveCameraController =
        widget.liveCameraController ??
        LiveCameraViewModel(
          backendAddressProvider: () => widget.controller.backendAddress,
        );
    _proactiveObservationSpeaker = ProactiveObservationSpeaker(
      sessionGate: _voiceCoordinator.sessionGate,
      synthesizer: _voiceCoordinator.synthesizer,
      languageProvider: () => widget.controller.locale.languageCode,
      userInteractionBusy: () =>
          widget.controller.userQuestionInProgress ||
          _liveCameraController.questionLoading ||
          (_voiceCoordinator.state != VoiceInteractionState.idle &&
              _voiceCoordinator.state != VoiceInteractionState.error),
      pausePassiveWakeListener: _wakeWordCoordinator.pauseForProactiveSpeech,
    );
    _liveCameraController.setProactiveObservationListener(
      _proactiveObservationSpeaker.handle,
    );
    _historicalAskService = HistoricalAskService(controller: widget.controller);
    _handsFreeController = HandsFreeAssistantController(
      appController: widget.controller,
      wakeWordCoordinator: _wakeWordCoordinator,
      voiceCoordinator: _voiceCoordinator,
      cameraController: _liveCameraController,
      historicalAskService: _historicalAskService,
    );
    _languageCode = widget.controller.locale.languageCode;
    _proactiveObservationsEnabled =
        widget.controller.proactiveObservationsEnabled;
    widget.controller.addListener(_handleControllerChanged);
    _liveCameraController.addListener(_handleLiveCameraChanged);
    unawaited(
      _liveCameraController.setProactiveObservationsEnabled(
        _proactiveObservationsEnabled,
      ),
    );
    _wakeWordCoordinator.setActiveQuestionTarget(
      HandsFreeQuestionTargets.historical,
    );
  }

  void _handleControllerChanged() {
    final languageCode = widget.controller.locale.languageCode;
    if (languageCode != _languageCode) {
      _languageCode = languageCode;
      unawaited(_wakeWordCoordinator.updateLanguage(languageCode));
    }

    final enabled = widget.controller.proactiveObservationsEnabled;
    if (enabled != _proactiveObservationsEnabled) {
      _proactiveObservationsEnabled = enabled;
      if (!enabled) unawaited(_proactiveObservationSpeaker.cancel());
      unawaited(_liveCameraController.setProactiveObservationsEnabled(enabled));
    }
    if (widget.controller.userQuestionInProgress) {
      unawaited(_proactiveObservationSpeaker.cancel());
    }
  }

  void _handleLiveCameraChanged() {
    if (_liveCameraController.questionLoading ||
        _liveCameraController.state != LiveCameraState.streaming ||
        !_liveCameraController.proactiveObservationsEnabled) {
      unawaited(_proactiveObservationSpeaker.cancel());
    }
  }

  @override
  void dispose() {
    widget.controller.removeListener(_handleControllerChanged);
    _liveCameraController.removeListener(_handleLiveCameraChanged);
    _liveCameraController.setProactiveObservationListener(null);
    unawaited(_shutdownOwnedVoiceResources());
    super.dispose();
  }

  Future<void> _shutdownOwnedVoiceResources() async {
    await _proactiveObservationSpeaker.shutdown();
    await _handsFreeController.shutdown();
    if (_ownsLiveCameraController) await _liveCameraController.shutdown();
    if (_ownsWakeWordCoordinator) await _wakeWordCoordinator.shutdown();
    if (_ownsVoiceCoordinator) await _voiceCoordinator.shutdown();
  }

  void _select(int index) {
    if (index == _selectedIndex) return;
    if (_selectedIndex == 3) {
      unawaited(_handsFreeController.setScreenActive(false));
    }
    unawaited(_voiceCoordinator.cancel());
    if (index == 3) {
      _handsFreeController.activateTarget();
      unawaited(_handsFreeController.setScreenActive(true));
    } else {
      _wakeWordCoordinator.setActiveQuestionTarget(
        index == 1
            ? HandsFreeQuestionTargets.liveCamera
            : HandsFreeQuestionTargets.historical,
      );
    }
    setState(() => _selectedIndex = index);
  }

  void _openHistory(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => Scaffold(
          appBar: AppBar(title: Text(l10n.history)),
          body: AuroraBackground(
            child: ListenableBuilder(
              listenable: widget.controller,
              builder: (context, _) =>
                  HistoryScreen(controller: widget.controller),
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: Listenable.merge([widget.controller, _wakeWordCoordinator]),
      builder: (context, _) => _buildShell(context),
    );
  }

  Widget _buildShell(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final destinations = <_Destination>[
      _Destination(Icons.home_outlined, Icons.home, l10n.home),
      _Destination(Icons.videocam_outlined, Icons.videocam, l10n.liveCamera),
      _Destination(Icons.auto_awesome_outlined, Icons.auto_awesome, l10n.askAi),
      _Destination(
        Icons.hearing_outlined,
        Icons.hearing,
        l10n.handsFreeNavigation,
      ),
      _Destination(Icons.settings_outlined, Icons.settings, l10n.settings),
    ];
    final screens = <Widget>[
      HomeScreen(
        controller: widget.controller,
        onNavigate: _select,
        onOpenHistory: () => _openHistory(context),
      ),
      LiveCameraScreen(
        appController: widget.controller,
        cameraController: _liveCameraController,
        voiceCoordinator: _voiceCoordinator,
        wakeWordCoordinator: _wakeWordCoordinator,
      ),
      AskAiScreen(
        controller: widget.controller,
        voiceCoordinator: _voiceCoordinator,
        wakeWordCoordinator: _wakeWordCoordinator,
      ),
      HandsFreeAssistantScreen(controller: _handsFreeController),
      SettingsScreen(
        controller: widget.controller,
        speechSynthesizer: _voiceCoordinator.synthesizer,
      ),
    ];
    final textScaler = MediaQuery.textScalerOf(context);
    final toolbarHeight = textScaler.scale(22) + 34;
    final navigationHeight = textScaler.scale(12) * 2 + 62;

    return LayoutBuilder(
      builder: (context, constraints) {
        final useRail = constraints.maxWidth >= 900;
        final content = AuroraBackground(
          child: FocusTraversalGroup(
            child: IndexedStack(index: _selectedIndex, children: screens),
          ),
        );

        return Scaffold(
          appBar: AppBar(
            toolbarHeight: toolbarHeight,
            titleSpacing: 20,
            title: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const _BrandMark(size: 36),
                const SizedBox(width: AppTokens.space12),
                Flexible(child: Text(destinations[_selectedIndex].label)),
              ],
            ),
            actions: [
              if (_wakeWordCoordinator.enabled)
                Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: Tooltip(
                    message: _wakeStatus(l10n),
                    child: Semantics(
                      label: _wakeStatus(l10n),
                      liveRegion: true,
                      child: Icon(
                        _wakeWordCoordinator.microphoneActive
                            ? Icons.mic
                            : _wakeWordCoordinator.state == WakeWordState.error
                            ? Icons.error_outline
                            : Icons.hearing,
                        color: _wakeWordCoordinator.state == WakeWordState.error
                            ? Theme.of(context).colorScheme.error
                            : Theme.of(context).colorScheme.primary,
                      ),
                    ),
                  ),
                ),
              Padding(
                padding: const EdgeInsetsDirectional.only(end: 16),
                child: Tooltip(
                  message: widget.controller.hasBackendAddress
                      ? l10n.backendConfigured
                      : l10n.backendNotConfigured,
                  child: Semantics(
                    label: widget.controller.hasBackendAddress
                        ? l10n.backendConfigured
                        : l10n.backendNotConfigured,
                    child: Icon(
                      widget.controller.hasBackendAddress
                          ? Icons.cloud_done_outlined
                          : Icons.cloud_off_outlined,
                      color: widget.controller.hasBackendAddress
                          ? Theme.of(context).colorScheme.primary
                          : Theme.of(context).colorScheme.error,
                    ),
                  ),
                ),
              ),
            ],
          ),
          body: useRail
              ? Row(
                  children: [
                    NavigationRail(
                      selectedIndex: _selectedIndex,
                      onDestinationSelected: _select,
                      labelType: NavigationRailLabelType.all,
                      groupAlignment: -0.72,
                      leading: const Padding(
                        padding: EdgeInsets.fromLTRB(12, 20, 12, 28),
                        child: _RailBrand(),
                      ),
                      destinations: destinations
                          .map(
                            (destination) => NavigationRailDestination(
                              icon: Icon(destination.icon),
                              selectedIcon: Icon(destination.selectedIcon),
                              label: Text(destination.label),
                            ),
                          )
                          .toList(growable: false),
                    ),
                    const VerticalDivider(width: 1),
                    Expanded(child: content),
                  ],
                )
              : content,
          bottomNavigationBar: useRail
              ? null
              : DecoratedBox(
                  decoration: BoxDecoration(
                    border: Border(
                      top: BorderSide(
                        color: Theme.of(context).colorScheme.outlineVariant,
                      ),
                    ),
                  ),
                  child: NavigationBar(
                    height: navigationHeight,
                    selectedIndex: _selectedIndex,
                    onDestinationSelected: _select,
                    destinations: destinations
                        .map(
                          (destination) => NavigationDestination(
                            icon: Icon(destination.icon),
                            selectedIcon: Icon(destination.selectedIcon),
                            label: destination.label,
                            tooltip: destination.label,
                          ),
                        )
                        .toList(growable: false),
                  ),
                ),
        );
      },
    );
  }

  String _wakeStatus(AppLocalizations l10n) {
    return switch (_wakeWordCoordinator.state) {
      WakeWordState.disabled => l10n.handsFreeDisabled,
      WakeWordState.standby => l10n.handsFreeStandby,
      WakeWordState.listening => l10n.handsFreeListening,
      WakeWordState.acknowledging => l10n.handsFreeAcknowledging,
      WakeWordState.conversation => l10n.handsFreeConversation,
      WakeWordState.error => l10n.handsFreeError,
    };
  }
}

class _Destination {
  const _Destination(this.icon, this.selectedIcon, this.label);

  final IconData icon;
  final IconData selectedIcon;
  final String label;
}

class _BrandMark extends StatelessWidget {
  const _BrandMark({required this.size});

  final double size;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      label: 'NORYA',
      child: ExcludeSemantics(
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: scheme.primary,
            borderRadius: BorderRadius.circular(size * 0.32),
            boxShadow: [
              BoxShadow(
                color: context.norya.halo.withValues(alpha: 0.28),
                blurRadius: 0,
                spreadRadius: 4,
              ),
            ],
          ),
          alignment: Alignment.center,
          child: Text(
            'N',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
              color: scheme.onPrimary,
              fontWeight: FontWeight.w800,
            ),
          ),
        ),
      ),
    );
  }
}

class _RailBrand extends StatelessWidget {
  const _RailBrand();

  @override
  Widget build(BuildContext context) {
    return Semantics(
      header: true,
      label: 'NORYA',
      child: Column(
        children: [
          const _BrandMark(size: 46),
          const SizedBox(height: AppTokens.space12),
          Text(
            'NORYA',
            style: Theme.of(context).textTheme.labelMedium?.copyWith(
              color: context.norya.onNavigation,
              fontWeight: FontWeight.w800,
              letterSpacing: 1.4,
            ),
          ),
        ],
      ),
    );
  }
}
