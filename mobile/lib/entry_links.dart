import 'cloud.dart';
import 'comment_links.dart' show postAddress;
import 'proof_links.dart';
import 'survey.dart' show formAddress;

typedef EntryLink = ({String label, String address});

final _domain = RegExp(
  r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$',
);
final _redirect = RegExp(
  r'/(?:redirect(?:or)?|out(?:link)?|f?go|l\.php|intent|search|share|sharer|login|oauth)(?:[./]|$)',
  caseSensitive: false,
);
final _privateParameter = RegExp(
  r'^(?:(?:redirect|return|target|dest|next|continue|link|goto|out)(?:_?url|_?uri)?|url|(?:access_|refresh_)?token|password|email|phone|session|auth|entry\.\d+)$',
  caseSensitive: false,
);
const _intermediaries = {
  'freeticket.co.kr',
  'eventhouse.kr',
  'suto.co.kr',
  'ddalkak.work',
  'linkareer.com',
  'wevity.com',
  'all-con.co.kr',
  'contestkorea.com',
  'linktr.ee',
  'linktree.com',
  'litt.ly',
  'link.inpock.co.kr',
  'inpf.link',
  'linkmix.co.kr',
  'linkin.bio',
  'bio.site',
  'beacons.ai',
  'linkbio.co.kr',
  'naver.me',
  'me2.do',
  'bit.ly',
  'bitly.com',
  't.co',
  'tinyurl.com',
  'goo.gl',
  'vo.la',
  'han.gl',
  'url.kr',
  'shorturl.at',
  'buly.kr',
  'm.site.naver.com',
  'fb.me',
  'fb.watch',
  'kakao.link',
  'forms.gle',
  'l.instagram.com',
  'l.facebook.com',
  'lm.facebook.com',
  'search.naver.com',
  'calendar.google.com',
  'bing.com',
  'search.daum.net',
};

/// Navigation only. Never use AI-generated evidence or a search result as a
/// direct link. Strip form answers, blocked redirects and credentials before
/// passing a URL to Android's browser.
String? _address(Object? raw, {bool source = false}) {
  if (raw is! String ||
      raw.length > 2048 ||
      !raw.startsWith('https://') ||
      RegExp(
        r'[\s\\\x00-\x1f\x7f]|%2e|%2f|%5c|/\.\.?(?:/|$)',
        caseSensitive: false,
      ).hasMatch(raw.split(RegExp(r'[?#]')).first))
    return null;
  try {
    final uri = Uri.parse(raw);
    final host = uri.host;
    if (!_domain.hasMatch(host) ||
        uri.authority != host ||
        const {
          'localhost',
          'internal',
          'lan',
          'local',
        }.contains(host.split('.').last))
      return null;
    final form = formAddress(raw, short: host == 'forms.gle');
    if (form != null) return form;
    if (host == 'form.naver.com' ||
        host == 'docs.google.com' ||
        host.startsWith('form.naver.com.') ||
        host.startsWith('docs.google.com.'))
      return null;
    if (!source &&
        (_intermediaries.any((h) => host == h || host.endsWith('.$h')) ||
            uri.path.replaceAll('/', '').isEmpty &&
                host != 'bizformplus.kakao.com'))
      return null;
    final path = Uri.decodeComponent(uri.path);
    if (source &&
        RegExp(
          r'^https://www[.]eventhouse[.]kr/sites/fgo[.]php[?]fnum=[0-9]+-[a-zA-Z0-9]+&go=2$',
        ).hasMatch(raw))
      return raw;
    if (_redirect.hasMatch(path) || RegExp(r'[\x00-\x1f\\\x7f]').hasMatch(path))
      return null;
    if (uri.queryParametersAll.keys.any(_privateParameter.hasMatch))
      return null;
    return postAddress(raw) ?? uri.removeFragment().toString();
  } on FormatException {
    return null;
  }
}

String? eventDirectLink(Json event) => _address(event['directUrl']);
String? eventSourceLink(Json event) => _address(event['url'], source: true);

/// Server-provided direct links (including a member's saved choice) take
/// precedence. Unverified candidates are explicitly separated from the source.
List<EntryLink> eventEntryLinks(Json event) {
  final unique = <String, String>{};
  void add(String? address, String label) {
    if (address != null) unique.putIfAbsent(address, () => label);
  }

  final direct = eventDirectLink(event);
  add(direct, event['directKind'] == 'saved' ? '내가 저장한 응모 링크' : '최종 응모 링크');
  for (final url in proofForms(event)) {
    add(url, formAddress(url) != null ? '공지에 포함된 설문' : '공지에 포함된 응모 링크');
  }
  for (final url in proofChannels(event)) {
    add(url, '관련 채널 · 게시물');
  }
  add(eventSourceLink(event), '출처 원문');
  final analysis = event['analysis'];
  final candidates = analysis is Map ? analysis['links'] : null;
  if (direct == null && candidates is List) {
    for (final item in candidates.whereType<Map>().take(5)) {
      add(_address(item['url']), '검색 후보 · 직접 확인 필요');
    }
  }
  return [
    for (final link in unique.entries) (label: link.value, address: link.key),
  ];
}
