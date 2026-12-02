import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../api/fast_api_client.dart';
import 'device_credential.dart';

class DeviceAuthApi {
  DeviceAuthApi({
    required String baseUrl,
    http.Client? client,
    this.requestTimeout = const Duration(seconds: 15),
  }) : _baseUri = _validatedBaseUri(baseUrl),
       _client = client ?? http.Client();

  final Uri _baseUri;
  final http.Client _client;
  final Duration requestTimeout;

  Future<DeviceCredential> claimPairingCode({
    required String pairingCode,
    required String deviceName,
  }) async {
    try {
      final response = await _client
          .post(
            _endpoint('/api/v1/auth/pairing-codes/claim'),
            headers: const {
              'Content-Type': 'application/json',
              'Cache-Control': 'no-store',
            },
            body: jsonEncode({
              'pairing_code': pairingCode,
              'device_name': deviceName,
            }),
          )
          .timeout(requestTimeout);
      if (response.statusCode == 401 || response.statusCode == 422) {
        throw const ApiException('pairing_code_invalid');
      }
      _ensureSuccess(response);
      return DeviceCredential.fromJson(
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

  Future<DeviceIdentity> currentDevice(String accessToken) async {
    try {
      final response = await _client
          .get(
            _endpoint('/api/v1/auth/device'),
            headers: {
              'Authorization': 'Bearer $accessToken',
              'Cache-Control': 'no-store',
            },
          )
          .timeout(requestTimeout);
      if (response.statusCode == 401 || response.statusCode == 403) {
        throw const ApiException('device_credential_rejected');
      }
      _ensureSuccess(response);
      return DeviceIdentity.fromJson(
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

  void close() => _client.close();

  Uri _endpoint(String path) => _baseUri.replace(
    path: '${_baseUri.path.replaceAll(RegExp(r'/+$'), '')}$path',
  );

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

  static void _ensureSuccess(http.Response response) {
    if (response.statusCode >= 200 && response.statusCode < 300) return;
    if (response.statusCode == 429) {
      throw const ApiException('too_many_requests');
    }
    if (response.statusCode == 503) {
      throw const ApiException('service_unavailable');
    }
    throw ApiException('http_${response.statusCode}');
  }
}
