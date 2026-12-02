enum VisionProvider { ollama, openai }

class VisionProviderSettings {
  const VisionProviderSettings({
    required this.provider,
    required this.cloudVisionConsent,
    required this.cloudVisionConsentedAt,
    required this.cloudVisionConsentVersion,
    required this.cloudProcessingDisclosure,
    required this.openAiConfigured,
    required this.openAiModel,
    required this.cloudMaxImages,
    required this.cloudDailyRequestLimit,
    required this.cloudMonthlyRequestLimit,
    required this.cloudDailySpendLimitMicrousd,
    required this.cloudMonthlySpendLimitMicrousd,
  });

  final VisionProvider provider;
  final bool cloudVisionConsent;
  final DateTime? cloudVisionConsentedAt;
  final String? cloudVisionConsentVersion;
  final String cloudProcessingDisclosure;
  final bool openAiConfigured;
  final String openAiModel;
  final int cloudMaxImages;
  final int cloudDailyRequestLimit;
  final int cloudMonthlyRequestLimit;
  final int cloudDailySpendLimitMicrousd;
  final int cloudMonthlySpendLimitMicrousd;

  factory VisionProviderSettings.fromJson(Map<String, dynamic> json) {
    final provider = switch (json['provider']) {
      'ollama' => VisionProvider.ollama,
      'openai' => VisionProvider.openai,
      _ => throw const FormatException('Unsupported vision provider.'),
    };
    final consentedAt = json['cloud_vision_consented_at'];
    return VisionProviderSettings(
      provider: provider,
      cloudVisionConsent: json['cloud_vision_consent'] as bool,
      cloudVisionConsentedAt: consentedAt == null
          ? null
          : DateTime.parse(consentedAt as String),
      cloudVisionConsentVersion:
          json['cloud_vision_consent_version'] as String?,
      cloudProcessingDisclosure: json['cloud_processing_disclosure'] as String,
      openAiConfigured: json['openai_configured'] as bool,
      openAiModel: json['openai_model'] as String,
      cloudMaxImages: json['cloud_max_images'] as int,
      cloudDailyRequestLimit: json['cloud_daily_request_limit'] as int,
      cloudMonthlyRequestLimit: json['cloud_monthly_request_limit'] as int,
      cloudDailySpendLimitMicrousd:
          json['cloud_daily_spend_limit_microusd'] as int,
      cloudMonthlySpendLimitMicrousd:
          json['cloud_monthly_spend_limit_microusd'] as int,
    );
  }
}
