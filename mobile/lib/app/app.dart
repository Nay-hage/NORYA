import 'package:material_ui/material_ui.dart';
import 'package:cupertino_ui/cupertino_ui.dart' as cupertino;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;

import '../core/theme/app_theme.dart';
import '../core/voice/voice_interaction_coordinator.dart';
import '../core/voice/wake_word_coordinator.dart';
import '../features/live_camera/presentation/live_camera_view_model.dart';
import '../l10n/generated/app_localizations.dart';
import 'app_controller.dart';
import 'app_shell.dart';

class MultimediaAiApp extends StatelessWidget {
  const MultimediaAiApp({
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
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        return MaterialApp(
          debugShowCheckedModeBanner: false,
          onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
          theme: AppTheme.light(
            locale: controller.locale,
            highContrast: controller.highContrastEnabled,
          ),
          darkTheme: AppTheme.dark(
            locale: controller.locale,
            highContrast: controller.highContrastEnabled,
          ),
          highContrastTheme: AppTheme.light(
            locale: controller.locale,
            highContrast: true,
          ),
          highContrastDarkTheme: AppTheme.dark(
            locale: controller.locale,
            highContrast: true,
          ),
          themeMode: ThemeMode.system,
          locale: controller.locale,
          supportedLocales: AppLocalizations.supportedLocales,
          localizationsDelegates: const [
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            cupertino.GlobalCupertinoLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
          ],
          home: AppShell(
            controller: controller,
            liveCameraController: liveCameraController,
            voiceCoordinator: voiceCoordinator,
            wakeWordCoordinator: wakeWordCoordinator,
          ),
        );
      },
    );
  }
}
