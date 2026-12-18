import 'cloud.dart';
import 'survey.dart' show sensitive;

final _post = RegExp(
  r'^https://([a-z.]+)(/[^?#]*)(?:\?([^#]*))?(?:#.*)?$',
  caseSensitive: false,
);
final _instagram = RegExp(
  r'^/(?:[A-Za-z0-9_][A-Za-z0-9_.]{0,29}/)?(p|reel|tv)/([A-Za-z0-9_-]{1,100})$',
);
const _user = r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}';
const _id = r'[A-Za-z0-9_-]{1,200}';
final _facebook = RegExp(
  '^/(?:$_user/(?:posts|videos)|groups/$_user/(?:posts|permalink)|reel|share(?:/[prv])?)/$_id\$',
);
final _postId = RegExp('^$_id\$');
final _accountId = RegExp(r'^[0-9]{1,30}$');

/// Build a fresh permalink from an allowed host and literal post path. Never
/// open the supplied URL itself or carry over arbitrary queries / fragments.
String? postAddress(String input) {
  if (input.length > 2048 || RegExp(r'[\x00-\x1f\x7f\\]').hasMatch(input)) {
    return null;
  }
  final raw = input.trim();
  if (RegExp(r'\s').hasMatch(raw)) return null;
  final match = _post.firstMatch(raw);
  if (match == null) return null;
  final host = match[1]!.toLowerCase();
  final path = match[2]!.replaceFirst(RegExp(r'/$'), '');
  if (const {
    'instagram.com',
    'www.instagram.com',
    'm.instagram.com',
  }.contains(host)) {
    final route = _instagram.firstMatch(path);
    return route == null
        ? null
        : 'https://www.instagram.com/${route[1]}/${route[2]}';
  }
  if (!const {
    'facebook.com',
    'www.facebook.com',
    'm.facebook.com',
    'web.facebook.com',
  }.contains(host)) {
    return null;
  }
  final base = 'https://www.facebook.com$path';
  if (_facebook.hasMatch(path)) return base;
  final keys = switch (path) {
    '/story.php' || '/permalink.php' => const ['story_fbid', 'id'],
    '/photo.php' || '/photo' => const ['fbid'],
    '/watch' => const ['v'],
    _ => null,
  };
  if (keys == null || match[3] == null) return null;
  try {
    final query = Uri.parse('?${match[3]}').queryParametersAll;
    final parts = <String>[];
    for (final key in keys) {
      final value = query[key]?.singleOrNull;
      final pattern = key == 'id' ? _accountId : _postId;
      if (value == null || !pattern.hasMatch(value)) return null;
      parts.add('$key=$value');
    }
    return '$base?${parts.join('&')}';
  } on FormatException {
    return null;
  }
}

final _links = RegExp(r'''https://[^\s<>"'\[\]{}()]+''', caseSensitive: false);
final _trailing = RegExp(r'[,.;!？。、]+$');
const _publicFields = ['title', 'steps', 'details', 'description'];

String? eventPost(Json event) {
  for (final key in [
    'directUrl',
    'url',
    'steps',
    'details',
    'description',
    'title',
    'relatedLinks',
  ]) {
    for (final link in _links.allMatches(event[key]?.toString() ?? '')) {
      final post = postAddress(link[0]!.replaceFirst(_trailing, ''));
      if (post != null) return post;
    }
  }
  return null;
}

final _social = RegExp(
  r'인스타|인별|페이스북|페북|instagram|facebook|\b(?:ig|fb|insta)\b',
  caseSensitive: false,
);
final _otherNetwork = RegExp(
  r'유튜브|youtube|youtu\.be|블로그|blog\.naver|틱톡|tiktok|트위터|twitter|카카오|스레드|threads',
  caseSensitive: false,
);
final _notNeeded = RegExp(
  r'댓글\s*(?:은|이|을|도)?\s*(?:불필요|금지|없는|없이|필요\s*없)|팔로우\s*만\s*(?:하면|으로|해도|참여|응모)',
);
final _intent = RegExp(r'댓글|친구\s*태그|기대평|응원글|comment', caseSensitive: false);

bool isCommentEvent(Json event) {
  final clues = [
    'title',
    'platform',
    'method',
    'steps',
    'details',
    'directUrl',
    'url',
  ].map((key) => event[key]).whereType<String>().join(' ');
  if (_notNeeded.hasMatch(clues)) return false;
  if (_social.hasMatch(clues) || eventPost(event) != null) return true;
  return !_otherNetwork.hasMatch(clues) && _intent.hasMatch(clues);
}

final _tokens = RegExp(
  r'''(?:https?://|www\.)\S+|(?:^|\s)[^\s@]*@[^\s@]+|[#＃＠]\S*''',
  caseSensitive: false,
);
final _secret = RegExp(
  r'(?:api[ _-]?key|secret|token|bearer|비밀키|토큰)\s*[:= ]|\bsk-[a-z0-9_-]{10,}',
  caseSensitive: false,
);

bool unsafeCommentInput(String value) =>
    _secret.hasMatch(value) ||
    sensitive(value) ||
    RegExp(r'[#＃＠]').hasMatch(value);

/// Only a short, visible public subject can prefill the AI input. Never use
/// captions, private notes or checklist text to make up a missing subject.
String commentTopic(String title) {
  final clean = title
      .replaceAll(_tokens, ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
  if (unsafeCommentInput(clean)) return '';
  return String.fromCharCodes(clean.runes.take(300));
}

String commentSource(Json event) {
  final source = _publicFields
      .map((key) => event[key])
      .whereType<String>()
      .map((value) => value.trim())
      .where((value) => value.isNotEmpty)
      .toSet()
      .join('\n');
  return String.fromCharCodes(source.runes.take(4000));
}
