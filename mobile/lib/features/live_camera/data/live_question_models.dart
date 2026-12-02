class LiveQuestionResponse {
  const LiveQuestionResponse({
    required this.answer,
    required this.language,
    required this.uncertain,
    required this.evidence,
  });

  final String answer;
  final String language;
  final bool uncertain;
  final LiveQuestionEvidence evidence;

  factory LiveQuestionResponse.fromJson(Map<String, dynamic> json) {
    return LiveQuestionResponse(
      answer: json['answer'] as String,
      language: json['language'] as String,
      uncertain: json['uncertain'] as bool,
      evidence: LiveQuestionEvidence.fromJson(
        json['evidence'] as Map<String, dynamic>,
      ),
    );
  }
}

class LiveQuestionEvidence {
  const LiveQuestionEvidence({required this.capturedAt, this.frameId});

  final String capturedAt;
  final int? frameId;

  factory LiveQuestionEvidence.fromJson(Map<String, dynamic> json) {
    return LiveQuestionEvidence(
      capturedAt: json['captured_at'] as String,
      frameId: json['frame_id'] as int?,
    );
  }
}
