import 'cloud.dart';

/// SNS names in filter order. An event can be on several, such as a Google
/// Form entry that also asks for an Instagram comment.
const snsNames = ['인스타그램', '페이스북', '유튜브', '블로그', '카카오', '스레드', 'X(트위터)', '틱톡'];

/// For an event whose platform says only "SNS".
const otherSns = '기타 SNS';

/// The SNS a stored platform value names, or null for forms, websites and
/// other non-SNS values. "SNS" itself maps to [otherSns].
String? snsName(String raw) {
  final key = raw.replaceAll(' ', '').toLowerCase();
  if (key.isEmpty) return null;
  if (key == 'sns') return otherSns;
  for (final (name, pattern) in _names) {
    if (pattern.hasMatch(key)) return name;
  }
  return null;
}

final _names = [
  ('인스타그램', RegExp(r'^(?:인스타(?:그램)?|instagram|insta|ig)$')),
  ('페이스북', RegExp(r'^(?:페이스북|페북|facebook|fb)$')),
  ('유튜브', RegExp(r'^(?:유튜브|youtube)$')),
  ('블로그', RegExp(r'^(?:블로그|네이버블로그|티스토리|blog|naverblog|tistory)$')),
  ('카카오', RegExp(r'^(?:카카오|카카오톡|카톡|카카오스토리|카카오톡채널|kakao|kakaotalk)$')),
  ('스레드', RegExp(r'^(?:스레드|threads)$')),
  ('X(트위터)', RegExp(r'^(?:x|트위터|엑스|twitter)$')),
  ('틱톡', RegExp(r'^(?:틱톡|tiktok)$')),
];

final _links = RegExp(r'''https?://[^\s<>"'\[\]{}()]+''', caseSensitive: false);

String? _hostSns(String host) {
  bool on(String domain) => host == domain || host.endsWith('.$domain');
  if (on('instagram.com') || on('instagr.am')) return '인스타그램';
  if (on('facebook.com') || on('fb.com') || on('fb.me')) return '페이스북';
  if (on('youtube.com') || on('youtu.be')) return '유튜브';
  if (on('blog.naver.com') || on('tistory.com') || on('brunch.co.kr')) {
    return '블로그';
  }
  if (on('pf.kakao.com') || on('story.kakao.com') || on('open.kakao.com')) {
    return '카카오';
  }
  if (on('threads.net') || on('threads.com')) return '스레드';
  if (on('x.com') || on('twitter.com')) return 'X(트위터)';
  if (on('tiktok.com')) return '틱톡';
  return null;
}

/// Words that name an SNS in a notice. Kakao needs a channel or story word,
/// since 카카오페이 and 카카오톡 선물하기 are prizes, not where to enter;
/// YouTube Premium and Music are prizes too.
final _words = [
  ('인스타그램', RegExp(r'인스타|인별|릴스|instagram|\binsta\b', caseSensitive: false)),
  ('페이스북', RegExp(r'페이스북|페북|facebook', caseSensitive: false)),
  (
    '유튜브',
    RegExp(
      r'(?:유튜브|youtube)(?!\s*(?:프리미엄|뮤직|premium|music))',
      caseSensitive: false,
    ),
  ),
  ('블로그', RegExp(r'블로그|티스토리|blog', caseSensitive: false)),
  ('카카오', RegExp(r'(?:카카오톡?|카톡)\s*(?:채널|스토리|플러스\s*친구)|플친|카카오스토리')),
  ('스레드', RegExp(r'스레드|threads', caseSensitive: false)),
  ('X(트위터)', RegExp(r'트위터|twitter|리트윗', caseSensitive: false)),
  ('틱톡', RegExp(r'틱톡|tiktok', caseSensitive: false)),
];

/// What a person does on an SNS. Long notices often end with a brand's
/// accounts, so a word there counts only beside one of these.
final _actions = RegExp(
  r'댓글|팔로우|팔로잉|좋아요|공유|구독|업로드|게시|태그|리그램|리포스트|스토리|DM|친구\s*추가|채널\s*추가|방문|참여|응모|인증',
  caseSensitive: false,
);

/// Every SNS this event involves, from its platform, its links and the
/// words of its steps. Forms are not SNS: see eventPlatforms in survey.dart.
Set<String> eventSns(Json e) {
  final out = <String>{};
  final named = snsName((e['platform'] ?? '').toString());
  if (named != null) out.add(named);
  for (final key in [
    'url',
    'directUrl',
    'entryUrl',
    'steps',
    'details',
    'description',
    'relatedLinks',
  ]) {
    for (final link in _links.allMatches(e[key]?.toString() ?? '')) {
      final host = Uri.tryParse(link[0]!)?.host.toLowerCase() ?? '';
      final sns = _hostSns(host);
      if (sns != null) out.add(sns);
    }
  }
  // Title, method and steps say how to enter; anywhere there counts.
  final plain = [
    'title',
    'method',
    'steps',
  ].map((k) => e[k]).whereType<String>().join('\n').replaceAll(_links, ' ');
  for (final (name, word) in _words) {
    if (word.hasMatch(plain)) out.add(name);
  }
  // In details, only a sentence that also says what to do there.
  final details = [
    'details',
    'description',
  ].map((k) => e[k]).whereType<String>().join('\n').replaceAll(_links, ' ');
  for (final sentence in details.split(RegExp(r'[\n\r]+|(?<=[.!?。])\s+'))) {
    if (!_actions.hasMatch(sentence)) continue;
    for (final (name, word) in _words) {
      if (word.hasMatch(sentence)) out.add(name);
    }
  }
  if (out.length > 1) out.remove(otherSns);
  return out;
}
