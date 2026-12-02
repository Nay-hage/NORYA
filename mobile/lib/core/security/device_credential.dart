class DeviceCredential {
  const DeviceCredential({
    required this.deviceId,
    required this.deviceName,
    required this.accessToken,
    required this.tokenType,
    required this.permission,
    required this.createdAt,
    required this.expiresAt,
  });

  final String deviceId;
  final String deviceName;
  final String accessToken;
  final String tokenType;
  final String permission;
  final DateTime createdAt;
  final DateTime expiresAt;

  bool isExpiredAt(DateTime now) => !expiresAt.isAfter(now.toUtc());

  Map<String, dynamic> toJson() => {
    'device_id': deviceId,
    'device_name': deviceName,
    'access_token': accessToken,
    'token_type': tokenType,
    'permission': permission,
    'created_at': createdAt.toUtc().toIso8601String(),
    'expires_at': expiresAt.toUtc().toIso8601String(),
  };

  factory DeviceCredential.fromJson(Map<String, dynamic> json) {
    final credential = DeviceCredential(
      deviceId: json['device_id'] as String,
      deviceName: json['device_name'] as String,
      accessToken: json['access_token'] as String,
      tokenType: json['token_type'] as String,
      permission: json['permission'] as String,
      createdAt: DateTime.parse(json['created_at'] as String).toUtc(),
      expiresAt: DateTime.parse(json['expires_at'] as String).toUtc(),
    );
    if (credential.deviceId.isEmpty ||
        credential.deviceName.isEmpty ||
        credential.accessToken.isEmpty ||
        credential.tokenType.toLowerCase() != 'bearer' ||
        credential.permission != 'application') {
      throw const FormatException('Invalid device credential');
    }
    return credential;
  }
}

class DeviceIdentity {
  const DeviceIdentity({
    required this.deviceId,
    required this.deviceName,
    required this.permission,
    required this.createdAt,
    required this.expiresAt,
    this.revokedAt,
  });

  final String deviceId;
  final String deviceName;
  final String permission;
  final DateTime createdAt;
  final DateTime expiresAt;
  final DateTime? revokedAt;

  factory DeviceIdentity.fromJson(Map<String, dynamic> json) => DeviceIdentity(
    deviceId: json['device_id'] as String,
    deviceName: json['device_name'] as String,
    permission: json['permission'] as String,
    createdAt: DateTime.parse(json['created_at'] as String).toUtc(),
    expiresAt: DateTime.parse(json['expires_at'] as String).toUtc(),
    revokedAt: json['revoked_at'] == null
        ? null
        : DateTime.parse(json['revoked_at'] as String).toUtc(),
  );
}
