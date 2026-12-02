import 'dart:convert';

String? providerApiErrorCode(int statusCode, String responseBody) {
  String detail = '';
  try {
    final payload = jsonDecode(responseBody);
    if (payload is Map<String, dynamic> && payload['detail'] is String) {
      detail = (payload['detail'] as String).toLowerCase();
    }
  } on FormatException {
    // A malformed error body is handled by the ordinary HTTP status mapping.
  }

  if (statusCode == 409 &&
      (detail.contains('explicit consent') ||
          detail.contains('consent is required'))) {
    return 'cloud_consent_required';
  }
  if ((statusCode == 409 || statusCode == 503) &&
      detail.contains('not configured')) {
    return 'provider_not_configured';
  }
  if (statusCode == 429 &&
      (detail.contains('usage limit') || detail.contains('spending limit'))) {
    return 'provider_spending_limit';
  }
  if (statusCode == 429 && detail.contains('rate limited')) {
    return 'provider_rate_limited';
  }
  if (statusCode == 503 && detail.contains('privacy processing')) {
    return 'provider_privacy_failure';
  }
  if (statusCode == 503 && detail.contains('vision service is unavailable')) {
    return 'provider_unavailable';
  }
  if (statusCode == 502 && detail.contains('invalid response')) {
    return 'provider_invalid_response';
  }
  if (statusCode == 504 && detail.contains('vision service timed out')) {
    return 'timeout';
  }

  return null;
}
