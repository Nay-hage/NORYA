import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:multimedia_ai/app/app.dart';
import 'package:multimedia_ai/app/app_controller.dart';
import 'package:multimedia_ai/app/app_shell.dart';
import 'package:multimedia_ai/features/history/data/history_repository.dart';
import 'package:multimedia_ai/features/history/domain/history_entry.dart';
import 'package:multimedia_ai/features/history/presentation/history_screen.dart';
import 'package:multimedia_ai/features/live_camera/data/live_question_models.dart';
import 'package:multimedia_ai/features/live_camera/presentation/live_camera_view_model.dart';
import 'package:multimedia_ai/features/settings/data/settings_repository.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('Aurora Guidance mobile preview gallery', (tester) async {
    tester.view.devicePixelRatio = 3;
    tester.view.physicalSize = const Size(1290, 2796);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    SharedPreferences.setMockInitialValues({});
    await _loadPreviewFonts();

    final preferences = await SharedPreferences.getInstance();
    final controller = AppController(
      LocalHistoryRepository(preferences),
      SettingsRepository(preferences),
    );
    await controller.initialize();
    await controller.addHistory(
      HistoryEntry(
        id: 'preview-yesterday',
        question: 'Where did I leave my glasses?',
        answer: 'Your glasses were last seen beside the blue notebook.',
        language: 'en',
        createdAt: DateTime(2026, 10, 11, 9, 30),
        uncertain: false,
        evidence: const [],
      ),
    );
    await controller.addHistory(
      HistoryEntry(
        id: 'preview-today',
        question: 'What is in front of me?',
        answer: 'A wooden desk, a laptop, and a ceramic cup are visible.',
        language: 'en',
        createdAt: DateTime(2026, 10, 12, 14, 15),
        uncertain: false,
        evidence: const [],
      ),
    );

    await tester.pumpWidget(
      MultimediaAiApp(
        controller: controller,
        liveCameraController: _PreviewLiveCameraController(),
      ),
    );
    await tester.pumpAndSettle();
    await _capture(tester, 'goldens/aurora-home-en.png');

    await tester.tap(find.byType(NavigationDestination).at(1));
    await tester.pumpAndSettle();
    await _capture(tester, 'goldens/aurora-live-camera-en.png');

    await tester.tap(find.byType(NavigationDestination).at(3));
    await tester.pumpAndSettle();
    await _capture(tester, 'goldens/aurora-hands-free-en.png');

    await controller.setHighContrastEnabled(true);
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(4));
    await tester.pumpAndSettle();
    await _capture(tester, 'goldens/aurora-settings-high-contrast-en.png');

    await controller.setLocale(const Locale('ar'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(2));
    await tester.pumpAndSettle();
    await _capture(tester, 'goldens/aurora-ask-ar-rtl.png');

    await controller.setLocale(const Locale('en'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(NavigationDestination).at(0));
    await tester.pumpAndSettle();
    final historyButton = find.byTooltip('History');
    await tester.ensureVisible(historyButton);
    await tester.tap(historyButton);
    await tester.pumpAndSettle();
    await _capture(
      tester,
      'goldens/aurora-history-en.png',
      target: find.byType(HistoryScreen),
    );
  });
}

Future<void> _capture(
  WidgetTester tester,
  String path, {
  Finder? target,
}) async {
  await expectLater(target ?? find.byType(AppShell), matchesGoldenFile(path));
}

Future<void> _loadPreviewFonts() async {
  final fonts = <(String, String)>[
    (
      'AtkinsonHyperlegibleNext',
      'assets/fonts/AtkinsonHyperlegibleNext-Variable.ttf',
    ),
    ('NotoSansArabic', 'assets/fonts/NotoSansArabic-Variable.ttf'),
    ('MaterialIcons', 'fonts/MaterialIcons-Regular.otf'),
  ];
  for (final (family, asset) in fonts) {
    final loader = FontLoader(family)..addFont(rootBundle.load(asset));
    await loader.load();
  }
}

class _PreviewLiveCameraController extends ChangeNotifier
    implements LiveCameraController {
  bool _proactiveObservationsEnabled = false;

  @override
  bool get canAskQuestion => false;

  @override
  bool get canStart => true;

  @override
  bool get canStop => false;

  @override
  String? get errorCode => null;

  @override
  bool get hasPreview => false;

  @override
  bool get proactiveObservationsActive => false;

  @override
  bool get proactiveObservationsEnabled => _proactiveObservationsEnabled;

  @override
  String? get proactiveObservationsErrorCode => null;

  @override
  bool get questionLoading => false;

  @override
  LiveQuestionResponse? get questionResponse => null;

  @override
  String? get questionErrorCode => null;

  @override
  RTCVideoRenderer? get renderer => null;

  @override
  LiveCameraState get state => LiveCameraState.idle;

  @override
  Future<void> askQuestion(String question, String language) async {}

  @override
  void clearQuestion() {}

  @override
  Future<void> initialize() async {}

  @override
  void setProactiveObservationListener(ProactiveObservationHandler? listener) {}

  @override
  Future<void> setProactiveObservationsEnabled(bool enabled) async {
    _proactiveObservationsEnabled = enabled;
    notifyListeners();
  }

  @override
  Future<void> shutdown() async {}

  @override
  Future<void> start() async {}

  @override
  Future<void> stop() async {}
}
