import 'package:flutter/services.dart';

class AppVersionInfo {
  const AppVersionInfo({required this.version, required this.buildNumber});

  final String version;
  final String buildNumber;
}

class AppVersionService {
  AppVersionService({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel(_channelName);

  static const _channelName = 'com.multimediaai.norya/app_info';

  final MethodChannel _channel;

  Future<AppVersionInfo?> load() async {
    try {
      final values = await _channel.invokeMapMethod<String, dynamic>('version');
      final version = values?['version'];
      final buildNumber = values?['buildNumber'];
      if (version is! String ||
          version.trim().isEmpty ||
          buildNumber is! String ||
          buildNumber.trim().isEmpty) {
        return null;
      }
      return AppVersionInfo(
        version: version.trim(),
        buildNumber: buildNumber.trim(),
      );
    } on MissingPluginException {
      return null;
    } on PlatformException {
      return null;
    }
  }
}
