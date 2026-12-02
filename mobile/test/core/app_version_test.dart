import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multimedia_ai/core/platform/app_version.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const channel = MethodChannel('test.norya/app_info');

  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null);
  });

  test('loads the native application version and build number', () async {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          expect(call.method, 'version');
          return {'version': '1.0.0', 'buildNumber': '2'};
        });

    final value = await AppVersionService(channel: channel).load();

    expect(value?.version, '1.0.0');
    expect(value?.buildNumber, '2');
  });

  test('returns null when native version metadata is unavailable', () async {
    final value = await AppVersionService(channel: channel).load();
    expect(value, isNull);
  });
}
