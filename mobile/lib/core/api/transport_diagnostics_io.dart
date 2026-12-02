import 'dart:io';

import 'package:http/http.dart' as http;

class TransportDiagnostic {
  const TransportDiagnostic({
    required this.errorCode,
    required this.diagnosticCode,
    required this.cause,
    required this.stackTrace,
  });

  final String errorCode;
  final String diagnosticCode;
  final Object cause;
  final StackTrace stackTrace;
}

const _definiteDnsMessages = <String>[
  'failed host lookup',
  'nodename nor servname provided',
  'name or service not known',
  'no address associated with hostname',
];

const _definiteCertificateMessages = <String>[
  'certificate_verify_failed',
  'certificate verify failed',
  'certificate has expired',
  'certificate is not yet valid',
  'hostname mismatch',
  'unable to get local issuer certificate',
  'unknown ca',
];

bool _isDefiniteDnsFailure(SocketException error) {
  final message = error.message.toLowerCase();
  return _definiteDnsMessages.any(message.contains);
}

String _socketDiagnosticCode(SocketException error, {required bool dns}) {
  final osCode = error.osError?.errorCode;
  final category = dns ? 'dns_lookup_failure' : 'socket_network_failure';
  return osCode == null ? category : '${category}_os_$osCode';
}

TransportDiagnostic? classifyTransportFailure(
  Object error,
  StackTrace stackTrace,
) {
  if (error is TlsException) {
    final certificateFailure = _definiteCertificateMessages.any(
      error.message.toLowerCase().contains,
    );
    return TransportDiagnostic(
      errorCode: certificateFailure
          ? 'tls_validation_failed'
          : 'connection_failed',
      diagnosticCode: certificateFailure
          ? 'tls_certificate_validation_failure'
          : 'tls_handshake_failure',
      cause: error,
      stackTrace: stackTrace,
    );
  }
  if (error is SocketException) {
    final dns = _isDefiniteDnsFailure(error);
    return TransportDiagnostic(
      errorCode: dns ? 'dns_resolution_failed' : 'network_route_failed',
      diagnosticCode: _socketDiagnosticCode(error, dns: dns),
      cause: error,
      stackTrace: stackTrace,
    );
  }
  if (error is http.ClientException) {
    return TransportDiagnostic(
      errorCode: 'connection_failed',
      diagnosticCode: 'http_client_failure',
      cause: error,
      stackTrace: stackTrace,
    );
  }
  return null;
}
