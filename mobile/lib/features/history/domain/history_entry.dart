import '../../../core/api/ask_models.dart';

class HistoryEntry {
  const HistoryEntry({
    required this.id,
    required this.question,
    required this.answer,
    required this.language,
    required this.createdAt,
    required this.uncertain,
    required this.evidence,
  });

  final String id;
  final String question;
  final String answer;
  final String language;
  final DateTime createdAt;
  final bool uncertain;
  final List<AskEvidence> evidence;

  factory HistoryEntry.fromAsk({
    required String question,
    required AskResponse response,
  }) {
    final now = DateTime.now();
    return HistoryEntry(
      id: now.microsecondsSinceEpoch.toString(),
      question: question,
      answer: response.answer,
      language: response.language,
      createdAt: now,
      uncertain: response.uncertain,
      evidence: response.evidence,
    );
  }

  factory HistoryEntry.fromJson(Map<String, dynamic> json) {
    return HistoryEntry(
      id: json['id'] as String,
      question: json['question'] as String,
      answer: json['answer'] as String,
      language: json['language'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      uncertain: json['uncertain'] as bool? ?? false,
      evidence: (json['evidence'] as List<dynamic>? ?? const [])
          .map((item) => AskEvidence.fromJson(item as Map<String, dynamic>))
          .toList(growable: false),
    );
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'question': question,
    'answer': answer,
    'language': language,
    'created_at': createdAt.toIso8601String(),
    'uncertain': uncertain,
    'evidence': evidence.map((item) => item.toJson()).toList(growable: false),
  };
}
