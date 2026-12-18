import 'cloud.dart';
import 'comment_links.dart' show postAddress;
import 'survey.dart' show formLinks;

const _publicText = [
  'title',
  'platform',
  'method',
  'steps',
  'details',
  'description',
];
final _proof = RegExp(
  r'구독|팔로(?:우|잉|하기)|친구\s*추가|이웃\s*추가|채널\s*추가|'
  r'캡[처쳐]|스크린\s*[샷숏]|인증\s*(?:샷|사진|이미지|화면|자료)|'
  r'(?:참여|응모|댓글|시청|좋아요|공유|구매)\s*인증|(?:사진|이미지|화면)\s*(?:첨부|제출|업로드)|'
  r'\b(?:subscrib(?:e|ed|er|ers|ing)|subscription|follow(?:ing)?|screen[ -]?(?:shot|capture)s?|proof of \w+)\b',
  caseSensitive: false,
);
final _optional = RegExp(
  r'(?:구독|팔로우|캡[처쳐]|스크린\s*[샷숏]|인증\s*샷)\s*(?:은|는|이|가|을|를)?\s*(?:불필요|필요\s*없|없이|선택|취소)|'
  r'no (?:subscription|screenshot|follow) required',
  caseSensitive: false,
);

bool isProofEvent(Json event) {
  final conditions = event['conditions'];
  if (conditions is List &&
      conditions.any(
        (c) => c is Map && c['key'] == 'capture' && c['kind'] != 'exempt',
      ))
    return true;
  return _publicText.any((key) {
    final text = event[key];
    return text is String && _proof.hasMatch(text.replaceAll(_optional, ' '));
  });
}

final _link = RegExp(r'''https://[^\s<>"'\[\]{}()]+''');
final _punctuation = RegExp(r'[,.;!？。、]+$');
const _targets = ['directUrl', 'entryUrl', 'entryUrls', 'url'];

Iterable<Uri> _links(
  Json event, {
  bool directOnly = false,
  bool channels = false,
}) sync* {
  final page = event['channelPage'];
  for (final value in [
    if (channels && page is List && page.length == 2 && page[1] is String)
      page[1],
    ..._targets.map((key) => event[key]),
    if (!directOnly)
      ...[..._publicText, 'relatedLinks'].map((key) => event[key]),
  ]) {
    for (final match in _link.allMatches(value?.toString() ?? '')) {
      final raw = match[0]!.replaceFirst(_punctuation, '');
      if (raw.length > 2048 || RegExp(r'[\x00-\x1f\x7f\\]').hasMatch(raw))
        continue;
      final uri = Uri.tryParse(raw);
      // Disallow credentials, ports, path traversal and encoded hostnames.
      if (uri == null ||
          uri.host.isEmpty ||
          uri.userInfo.isNotEmpty ||
          Uri.encodeFull(
                raw.split(RegExp(r'[?#]')).first,
              ).replaceAll('%25', '%') !=
              'https://${uri.host}${uri.path}')
        continue;
      yield uri;
    }
  }
}

final _video = RegExp(r'^[a-zA-Z0-9_-]{11}$');
final _yt = RegExp(
  r'^/(?:@[\p{L}\p{N}_.-]{1,50}|(?:channel|user|c)/[\w.-]{1,100}|post/[\w-]{1,150}|(?:shorts|live)/[\w-]{11})(?:/(?:videos|shorts|community))?$',
  unicode: true,
);
final _reserved = RegExp(
  r'^/(?:accounts?|login|logout|signin|redirect|share|sharer|oauth|authorize|watch|profile\.php|l\.php|link|go|out|intent|search)(?:[./]|$)',
  caseSensitive: false,
);

String? _channel(Uri uri) {
  final path = uri.path.replaceFirst(RegExp(r'/$'), '');
  if (path.isEmpty) return null;
  final post = postAddress(uri.toString());
  if (post != null) return post;
  String? param(String key) => uri.queryParametersAll[key]?.singleOrNull;
  try {
    if (uri.host == 'youtu.be' ||
        const {
          'www.youtube.com',
          'youtube.com',
          'm.youtube.com',
        }.contains(uri.host)) {
      if (uri.host == 'youtu.be' || path == '/watch') {
        final video = uri.host == 'youtu.be' ? path.substring(1) : param('v');
        return video != null && _video.hasMatch(video)
            ? 'https://www.youtube.com/watch?v=$video'
            : null;
      }
      if (_yt.hasMatch(Uri.decodeComponent(path)))
        return 'https://www.youtube.com$path';
      return null;
    }
    if (const {
          'facebook.com',
          'www.facebook.com',
          'm.facebook.com',
          'web.facebook.com',
        }.contains(uri.host) &&
        path == '/profile.php') {
      final id = param('id');
      return id != null && RegExp(r'^\d{1,30}$').hasMatch(id)
          ? 'https://www.facebook.com/profile.php?id=$id'
          : null;
    }
    if (_reserved.hasMatch(path)) return null;
    switch (uri.host) {
      case 'instagram.com' || 'www.instagram.com' || 'm.instagram.com':
        if (RegExp(r'^/[\w][\w.]{0,29}$').hasMatch(path))
          return 'https://www.instagram.com$path';
      case 'facebook.com' ||
          'www.facebook.com' ||
          'm.facebook.com' ||
          'web.facebook.com':
        if (RegExp(r'^/[\w][\w.-]{0,99}$').hasMatch(path))
          return 'https://www.facebook.com$path';
      case 'pf.kakao.com':
        final channel = path.replaceFirst(RegExp(r'/friend$'), '');
        if (RegExp(r'^/_[\w-]{1,60}(?:/\d+)?$').hasMatch(channel))
          return 'https://pf.kakao.com$channel';
      case 'story.kakao.com':
        if (RegExp(r'^/ch/[\w-]{1,60}(?:/[\w-]+)?$').hasMatch(path))
          return 'https://story.kakao.com$path';
      case 'blog.naver.com' || 'm.blog.naver.com':
        final article = path == '/PostView.naver'
            ? '/${param('blogId') ?? ''}/${param('logNo') ?? ''}'
            : path;
        if (RegExp(r'^/[\w-]{1,60}(?:/\d{1,20})?$').hasMatch(article))
          return 'https://blog.naver.com$article';
    }
  } on FormatException {
    return null;
  }
  return null;
}

List<String> proofChannels(Json event) => _links(
  event,
  channels: true,
).map(_channel).whereType<String>().toSet().toList();

/// Prefer form pages. A general-purpose short link cannot prove its destination.
/// Without a form, offer only known event pages for manual attachment.
List<String> proofForms(Json event) {
  final forms = formLinks({
    ...event,
    'relatedLinks': [
      event['relatedLinks'],
      event['entryUrl'],
      event['entryUrls'],
      event['method'],
    ],
  }).where((url) => Uri.parse(url).host != 'naver.me').toSet();
  for (final uri in _links(event)) {
    if (uri.host == 'bizformplus.kakao.com' &&
        (uri.path.isEmpty || uri.path == '/') &&
        RegExp(r'^formId=MA-\d{1,12}$').hasMatch(uri.query)) {
      forms.add('https://bizformplus.kakao.com?${uri.query}');
    }
  }
  if (forms.isNotEmpty) return forms.toList();
  for (final uri in _links(event, directOnly: true)) {
    final post = postAddress(uri.toString());
    if (post != null) return [post];
    if (uri.host == 'mediahub.seoul.go.kr' &&
        RegExp(r'^/missions/\d+/?$').hasMatch(uri.path)) {
      return ['https://mediahub.seoul.go.kr${uri.path}'];
    }
    if (uri.host == 'blog.naver.com' || uri.host == 'm.blog.naver.com') {
      final blog = _channel(uri);
      if (blog != null && RegExp(r'/\d+$').hasMatch(blog)) return [blog];
    }
  }
  return [];
}
