import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app/app.dart';
import 'app/app_controller.dart';
import 'core/security/device_credential_store.dart';
import 'core/theme/font_licenses.dart';
import 'features/history/data/history_repository.dart';
import 'features/settings/data/settings_repository.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  FontLicenses.register();
  DeviceCredentialProviderRegistry.configure(defaultDeviceCredentialStore);

  final preferences = await SharedPreferences.getInstance();
  final controller = AppController(
    LocalHistoryRepository(preferences),
    SettingsRepository(preferences),
  );
  await controller.initialize();

  runApp(MultimediaAiApp(controller: controller));
}
