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

TransportDiagnostic? classifyTransportFailure(
  Object error,
  StackTrace stackTrace,
) {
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
