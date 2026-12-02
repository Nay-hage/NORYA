import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../security/device_credential_store.dart';
import 'ask_models.dart';
import 'privacy_models.dart';
import 'provider_error_mapper.dart';
import 'transport_diagnostics.dart';
import 'vision_provider_models.dart';

class FastApiClient {
  FastApiClient({
    required String baseUrl,
    http.Client? client,
    DeviceCredentialProvider? deviceCredentialProvider,
    this.requestTimeout = const Duration(seconds: 90),
    this.healthTimeout = const Duration(seconds: 10),
  }) : _baseUri = _validatedBaseUri(baseUrl),
       _client = client ?? http.Client(),
       _deviceCredentialProvider =
           deviceCredentialProvider ?? DeviceCredentialProviderRegistry.current;

  final Uri _baseUri;
  final http.Client _client;
  final DeviceCredentialProvider _deviceCredentialProvider;
  final Duration requestTimeout;
  final Duration healthTimeout;

  void close() => _client.close();

  static Uri _validatedBaseUri(String value) {
    final normalized = value.trim().replaceAll(RegExp(r'/+$'), '');
    final uri = Uri.tryParse(normalized);
    if (uri == null ||
        !uri.hasScheme ||
        !uri.hasAuthority ||
        (uri.scheme != 'http' && uri.scheme != 'https')) {
      throw const ApiException('invalid_backend_url');
    }
    return uri;
  }

  Uri _endpoint(String path) => _baseUri.replace(
    path: '${_baseUri.path.replaceAll(RegExp(r'/+$'), '')}$path',
  );

  Future<String> getRoot() async {
    try {
      final response = await _client.get(_endpoint('/')).timeout(healthTimeout);
      _ensureSuccess(response);
      final body = jsonDecode(response.body);
      if (body is! Map<String, dynamic> ||
          body['message'] is! String ||
          (body['message'] as String).trim().isEmpty) {
        throw const ApiException(
          'invalid_response',
          diagnosticCode: 'invalid_health_response',
        );
      }
      return body['message'] as String;
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException(
        'timeout',
        cause: error,
        causeStackTrace: stackTrace,
        diagnosticCode: 'request_timeout',
      );
    } on FormatException catch (error, stackTrace) {
      throw ApiException(
        'invalid_response',
        cause: error,
        causeStackTrace: stackTrace,
        diagnosticCode: 'invalid_json_response',
      );
    } on TypeError catch (error, stackTrace) {
      throw ApiException(
        'invalid_response',
        cause: error,
        causeStackTrace: stackTrace,
        diagnosticCode: 'invalid_response_schema',
      );
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<AskResponse> ask(AskRequest request) async {
    try {
      final authorization = await _deviceAuthorizationHeaders(
        contentTypeJson: true,
      );
      final response = await _client
          .post(
            _endpoint('/ask'),
            headers: authorization.headers,
            body: jsonEncode(request.toJson()),
          )
          .timeout(requestTimeout);
      await _ensureProtectedSuccess(
        response,
        credentialUsed: authorization.credentialUsed,
      );
      return AskResponse.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<PrivacyPreferences> getPrivacyPreferences() async {
    try {
      final authorization = await _deviceAuthorizationHeaders();
      final response = await _client
          .get(_endpoint('/api/v1/privacy'), headers: authorization.headers)
          .timeout(const Duration(seconds: 10));
      await _ensureProtectedSuccess(
        response,
        credentialUsed: authorization.credentialUsed,
      );
      return PrivacyPreferences.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<PrivacyPreferences> updatePrivacyPreferences({
    required String administratorToken,
    required bool visualMemoryConsent,
    required bool faceBlurringEnabled,
    required int? retentionDays,
  }) async {
    try {
      final response = await _client
          .put(
            _endpoint('/api/v1/privacy'),
            headers: {
              'Content-Type': 'application/json',
              'Authorization': 'Bearer $administratorToken',
            },
            body: jsonEncode({
              'visual_memory_consent': visualMemoryConsent,
              'face_blurring_enabled': faceBlurringEnabled,
              'retention_days': retentionDays,
            }),
          )
          .timeout(const Duration(seconds: 10));
      _ensureSuccess(response);
      return PrivacyPreferences.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<VisionProviderSettings> getVisionProviderSettings({
    required String administratorToken,
  }) async {
    try {
      final response = await _client
          .get(
            _endpoint('/api/v1/vision-provider'),
            headers: {'Authorization': 'Bearer $administratorToken'},
          )
          .timeout(const Duration(seconds: 10));
      _ensureSuccess(response);
      return VisionProviderSettings.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  Future<VisionProviderSettings> updateVisionProviderSettings({
    required String administratorToken,
    required VisionProvider provider,
    required bool cloudVisionConsent,
  }) async {
    try {
      final response = await _client
          .put(
            _endpoint('/api/v1/vision-provider'),
            headers: {
              'Authorization': 'Bearer $administratorToken',
              'Content-Type': 'application/json',
            },
            body: jsonEncode({
              'provider': provider.name,
              'cloud_vision_consent': cloudVisionConsent,
            }),
          )
          .timeout(const Duration(seconds: 10));
      _ensureSuccess(response);
      return VisionProviderSettings.fromJson(
        jsonDecode(response.body) as Map<String, dynamic>,
      );
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error, stackTrace) {
      throw ApiException.timeout(error, stackTrace);
    } on FormatException catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } on TypeError catch (error, stackTrace) {
      throw ApiException.invalidResponse(error, stackTrace);
    } catch (error, stackTrace) {
      ApiException.throwTransportFailure(error, stackTrace);
    }
  }

  static void _ensureSuccess(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) return;
    final providerError = providerApiErrorCode(
      response.statusCode,
      response.body,
    );
    if (providerError != null) throw ApiException(providerError);
    if (response.statusCode == 401) {
      throw const ApiException('administrator_authorization_required');
    }
    if (response.statusCode == 403) {
      throw const ApiException('administrator_authorization_rejected');
    }
    if (response.statusCode == 429) {
      throw const ApiException('too_many_requests');
    }
    if (response.statusCode == 503) {
      throw const ApiException('service_unavailable');
    }
    if (response.statusCode == 504) {
      throw const ApiException('timeout');
    }
    throw ApiException('http_${response.statusCode}');
  }

  Future<({Map<String, String> headers, bool credentialUsed})>
  _deviceAuthorizationHeaders({bool contentTypeJson = false}) async {
    final token = await _deviceCredentialProvider.readValidAccessToken();
    return (
      headers: {
        if (contentTypeJson) 'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      },
      credentialUsed: token != null,
    );
  }

  Future<void> _ensureProtectedSuccess(
    http.Response response, {
    required bool credentialUsed,
  }) async {
    if (response.statusCode == 401) {
      if (credentialUsed) {
        await _deviceCredentialProvider.rejectCredential();
        throw const ApiException('device_credential_rejected');
      }
      throw const ApiException('device_pairing_required');
    }
    _ensureSuccess(response);
  }
}

class ApiException implements Exception {
  const ApiException(
    this.code, {
    this.cause,
    this.causeStackTrace,
    this.diagnosticCode,
  });

  factory ApiException.timeout(TimeoutException cause, StackTrace stackTrace) =>
      ApiException(
        'timeout',
        cause: cause,
        causeStackTrace: stackTrace,
        diagnosticCode: 'request_timeout',
      );

  factory ApiException.invalidResponse(Object cause, StackTrace stackTrace) =>
      ApiException(
        'invalid_response',
        cause: cause,
        causeStackTrace: stackTrace,
        diagnosticCode: 'invalid_response_schema',
      );

  final String code;
  final Object? cause;
  final StackTrace? causeStackTrace;
  final String? diagnosticCode;

  static Never throwTransportFailure(Object error, StackTrace stackTrace) {
    final diagnostic = classifyTransportFailure(error, stackTrace);
    if (diagnostic == null) {
      Error.throwWithStackTrace(error, stackTrace);
    }
    Error.throwWithStackTrace(
      ApiException(
        diagnostic.errorCode,
        cause: diagnostic.cause,
        causeStackTrace: diagnostic.stackTrace,
        diagnosticCode: diagnostic.diagnosticCode,
      ),
      stackTrace,
    );
  }

  @override
  String toString() => diagnosticCode == null
      ? 'ApiException($code)'
      : 'ApiException($code, diagnostic: $diagnosticCode)';
}
