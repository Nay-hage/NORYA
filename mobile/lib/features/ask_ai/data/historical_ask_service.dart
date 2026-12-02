import '../../../app/app_controller.dart';
import '../../../core/api/ask_models.dart';
import '../../../core/api/fast_api_client.dart';
import '../../history/domain/history_entry.dart';

class HistoricalAskService {
  HistoricalAskService({required this.controller, this.clientFactory});

  final AppController controller;
  final FastApiClient Function(String baseUrl)? clientFactory;

  Future<AskResponse> ask(String question, String language) async {
    controller.beginUserQuestion();
    final client =
        clientFactory?.call(controller.backendAddress) ??
        FastApiClient(baseUrl: controller.backendAddress);
    try {
      final response = await client.ask(
        AskRequest(question: question, language: language),
      );
      await controller.addHistory(
        HistoryEntry.fromAsk(question: question, response: response),
      );
      return response;
    } finally {
      client.close();
      controller.endUserQuestion();
    }
  }
}
