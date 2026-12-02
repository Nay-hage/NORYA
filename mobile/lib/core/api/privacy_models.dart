class PrivacyPreferences {
  const PrivacyPreferences({
    required this.visualMemoryConsent,
    required this.faceBlurringEnabled,
    required this.retentionDays,
    required this.administrationEnabled,
  });

  final bool visualMemoryConsent;
  final bool faceBlurringEnabled;
  final int? retentionDays;
  final bool administrationEnabled;

  factory PrivacyPreferences.fromJson(Map<String, dynamic> json) {
    return PrivacyPreferences(
      visualMemoryConsent: json['visual_memory_consent'] as bool? ?? false,
      faceBlurringEnabled: json['face_blurring_enabled'] as bool? ?? true,
      retentionDays: json['retention_days'] as int?,
      administrationEnabled: json['administration_enabled'] as bool? ?? false,
    );
  }
}
