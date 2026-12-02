class AskRequest {
  const AskRequest({required this.question, required this.language});

  final String question;
  final String language;

  Map<String, dynamic> toJson() => {'question': question, 'language': language};
}

class AskEvidence {
  const AskEvidence({
    required this.frameId,
    required this.timestamp,
    required this.similarity,
  });

  final int frameId;
  final String timestamp;
  final double similarity;

  factory AskEvidence.fromJson(Map<String, dynamic> json) {
    return AskEvidence(
      frameId: json['frame_id'] as int,
      timestamp: json['timestamp'] as String,
      similarity: (json['similarity'] as num).toDouble(),
    );
  }

  Map<String, dynamic> toJson() => {
    'frame_id': frameId,
    'timestamp': timestamp,
    'similarity': similarity,
  };
}

class AskResponse {
  const AskResponse({
    required this.answer,
    required this.language,
    required this.evidence,
    required this.uncertain,
  });

  final String answer;
  final String language;
  final List<AskEvidence> evidence;
  final bool uncertain;

  factory AskResponse.fromJson(Map<String, dynamic> json) {
    return AskResponse(
      answer: json['answer'] as String,
      language: json['language'] as String,
      evidence: (json['evidence'] as List<dynamic>? ?? const [])
          .map((item) => AskEvidence.fromJson(item as Map<String, dynamic>))
          .toList(growable: false),
      uncertain: json['uncertain'] as bool,
    );
  }
}
