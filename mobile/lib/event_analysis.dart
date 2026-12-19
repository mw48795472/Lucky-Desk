import 'cloud.dart';
import 'survey.dart' show sensitive;

const maxNoticeLength = 1600;
const _labels = {
  '구독',
  '팔로우',
  '좋아요',
  '댓글',
  '공유',
  '친구 태그',
  '해시태그',
  '인증 캡처',
  '설문 작성',
  '응모 폼 제출',
  '퀴즈 정답',
  '영상 시청',
  '채널 추가',
  '사진 인증',
  '방문',
  '구매',
  '기타 참여',
};

final _linkOrHandle = RegExp(
  r'(?:https?://|www\.)\S+|[^\s@＠]*[@＠]\S+|(?:[a-z0-9-]+\.)+[a-z]{2,}\b\S*',
  caseSensitive: false,
);
final _secret = RegExp(
  r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f＠]|[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]|'
  r'(?:https?|ftp|file|tel|mailto|javascript|data):|(?:^|\s)//\S|<[^>]+>|'
  r'(?:api[ _-]?key|secret|token|bearer|비밀키|토큰)\s*[:= ]|\bsk-[a-z0-9_-]{10,}',
  caseSensitive: false,
);

bool privateNotice(String text) =>
    sensitive(text) || _linkOrHandle.hasMatch(text) || _secret.hasMatch(text);

/// Never serialize the event. Only these public fields may prefill the
/// editable preview. Do not clean or change edits after the user's review.
String noticeForAnalysis(Json event) {
  final lines = <String>{};
  for (final field in ['title', 'steps', 'details']) {
    final content = event[field];
    if (content is! String) continue;
    for (final line in content.split(RegExp(r'[\r\n]+'))) {
      // Drop contact lines as a whole, including the person's name.
      if (RegExp(r'\S[@＠]\S').hasMatch(line)) continue;
      final clean = line
          .replaceAll(_linkOrHandle, ' ')
          .replaceAll(RegExp(r'공식\s*계정'), '공식 채널')
          .replaceAll(RegExp(r'\s+'), ' ')
          .trim();
      if (clean.isNotEmpty && !privateNotice(clean)) lines.add(clean);
    }
  }
  return String.fromCharCodes(lines.join('\n').runes.take(maxNoticeLength));
}

typedef ParticipationStep = ({String label, String evidence, String priority});

/// An answer only describes steps supported by the exact text that was
/// approved. Links and executable actions never come from the model.
List<ParticipationStep> parseEventAnalysis(Json data, String source) {
  const invalid = CloudError('분석 근거를 확인하지 못했습니다. 공지를 확인하고 다시 시도하세요.');
  final steps = data['steps'];
  if (data.length != 1 || steps is! List || steps.length > 12) throw invalid;
  final results = <ParticipationStep>[];
  final seen = <String>{};
  for (final step in steps) {
    if (step is! Json || step.length != 3) throw invalid;
    final label = step['label'];
    final evidence = step['evidence'];
    final priority = step['priority'];
    if (label is! String ||
        !_labels.contains(label) ||
        priority is! String ||
        !const {'required', 'optional', 'check'}.contains(priority) ||
        evidence is! String ||
        evidence.trim().isEmpty ||
        evidence.runes.length > 160 ||
        !source.contains(evidence) ||
        !seen.add(label)) {
      throw invalid;
    }
    results.add((label: label, evidence: evidence, priority: priority));
  }
  return results;
}
