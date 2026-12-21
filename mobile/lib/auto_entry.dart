import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

import 'cloud.dart';
import 'survey.dart' show formAddress, formLinks;

/// A reason the entry is left to the user. Shown as is.
class Hold implements Exception {
  final String message;
  const Hold(this.message);
  @override
  String toString() => message;
}

const profileFields = [
  ('name', '이름', 40),
  ('phone', '연락처', 20),
  ('email', '이메일', 120),
  ('birth', '생년월일', 10),
  ('address', '주소', 200),
  ('instagram', '인스타그램 아이디', 40),
  ('nickname', '닉네임', 40),
];

/// Kept only in this app's private storage. Never sent to the web app.
class EntryProfile {
  final Map<String, String> values;
  final bool autoSubmit;
  const EntryProfile(this.values, {this.autoSubmit = false});
  String operator [](String key) => values[key] ?? '';

  static EntryProfile parse(String? raw) {
    Object? data;
    try {
      data = raw == null ? null : jsonDecode(raw);
    } catch (_) {}
    final map = data is Map ? data : const {};
    return EntryProfile({
      for (final (key, _, size) in profileFields)
        if (map[key] is String && (map[key] as String).length <= size)
          key: map[key] as String,
    }, autoSubmit: map['autoSubmit'] == true);
  }

  static EntryProfile input(Map<String, String> fields, bool autoSubmit) {
    final values = <String, String>{};
    for (final (key, label, size) in profileFields) {
      final value = (fields[key] ?? '').trim();
      if (value.length > size || RegExp(r'[\x00-\x1f\x7f]').hasMatch(value))
        throw CloudError('$label 길이나 형식을 확인하세요.');
      values[key] = value;
    }
    if (values['phone']!.isNotEmpty &&
        !RegExp(r'^[\d+\- ]{8,20}$').hasMatch(values['phone']!))
      throw const CloudError('연락처는 숫자와 - 만 입력하세요.');
    if (values['email']!.isNotEmpty &&
        !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(values['email']!))
      throw const CloudError('이메일 형식을 확인하세요.');
    if (values['birth']!.isNotEmpty &&
        !RegExp(r'^\d{4}-?\d{2}-?\d{2}$').hasMatch(values['birth']!))
      throw const CloudError('생년월일은 1990-01-31 형식으로 입력하세요.');
    return EntryProfile(values, autoSubmit: autoSubmit);
  }

  String encode() => jsonEncode({...values, 'autoSubmit': autoSubmit});
}

/// Results without answers or personal details.
class EntryLog {
  final String at, title, result, reason;
  const EntryLog(this.at, this.title, this.result, this.reason);
  Json toJson() => {
    'at': at,
    'title': title,
    'result': result,
    'reason': reason,
  };
  static const labels = {
    'submitted': '제출 완료',
    'opened': '폼 열기 (확인 대기)',
    'held': '보류',
  };
}

class EntryStore {
  static const _channel = MethodChannel('app.luckbunny/entry');
  final Future<String?> Function(String key) read;
  final Future<void> Function(String key, String value) write;
  EntryStore({
    Future<String?> Function(String key)? read,
    Future<void> Function(String key, String value)? write,
  }) : read =
           read ??
           ((key) => _channel.invokeMethod<String>('get', {'key': key})),
       write =
           write ??
           ((key, value) =>
               _channel.invokeMethod('set', {'key': key, 'value': value}));

  Future<EntryProfile> profile() async =>
      EntryProfile.parse(await read('profile'));
  Future<void> saveProfile(EntryProfile p) => write('profile', p.encode());

  Future<List<EntryLog>> log() async {
    try {
      final rows = jsonDecode(await read('log') ?? '[]') as List;
      return [
        for (final r in rows.cast<Map>())
          EntryLog(r['at'], r['title'], r['result'], r['reason']),
      ];
    } catch (_) {
      return [];
    }
  }

  Future<void> record(String title, String result, [String reason = '']) async {
    final rows = [
      EntryLog(
        DateTime.now()
            .toIso8601String()
            .substring(0, 16)
            .replaceFirst('T', ' '),
        title.length > 120 ? title.substring(0, 120) : title,
        result,
        reason.length > 160 ? reason.substring(0, 160) : reason,
      ),
      ...await log(),
    ].take(50);
    await write('log', jsonEncode([for (final r in rows) r.toJson()]));
  }
}

const _profileRules = [
  ('email', r'이메일|메일주소|e-?mail'),
  ('instagram', r'인스타|instagram|insta'),
  ('nickname', r'닉네임|nickname'),
  ('birth', r'생년월일|생년|생일|birth'),
  ('address', r'배송지|주소|address'),
  ('phone', r'연락처|전화|휴대폰|핸드폰|휴대전화|phone'),
  ('name', r'성함|성명|이름|^name$|수령인'),
];
final _consent = RegExp(r'동의|consent', caseSensitive: false);
final _refuse = RegExp(
  r'미동의|비동의|동의\s*(?:하지|안|않)|거부|disagree',
  caseSensitive: false,
);
final _captcha = RegExp(r'recaptcha|captcha|로봇이 아닙니다', caseSensitive: false);
// Sites whose terms restrict automated use.
const _blocked = ['suto.co.kr'];

String profileKey(String title) {
  final text = title.replaceAll(RegExp(r'\s'), '');
  for (final (key, pattern) in _profileRules) {
    if (RegExp(pattern, caseSensitive: false).hasMatch(text)) return key;
  }
  return '';
}

enum Kind { text, choice, multi, consent, manual }

class EntryQuestion {
  final String id, title, type;
  final Kind kind;
  final bool required;
  final List<String> options;
  final int page;
  String get profile => kind == Kind.text ? profileKey(title) : '';
  const EntryQuestion({
    required this.id,
    required this.title,
    required this.kind,
    this.required = false,
    this.options = const [],
    this.page = 1,
    this.type = '',
  });
}

class EntryForm {
  final String url, title;
  final bool naver, emailField, captcha;
  final List<EntryQuestion> questions;
  const EntryForm({
    required this.url,
    required this.title,
    required this.questions,
    this.naver = false,
    this.emailField = false,
    this.captcha = false,
  });
}

/// The single form of a selected, open event.
String entryUrl(Json event) {
  if (event['closed'] == true) throw const Hold('마감된 이벤트예요.');
  if (event['state'] != 'open') throw const Hold('이미 응모 기록이 있는 이벤트예요.');
  for (final key in ['directUrl', 'url']) {
    final host = Uri.tryParse(event[key]?.toString() ?? '')?.host ?? '';
    if (_blocked.any((b) => host == b || host.endsWith('.$b')))
      throw const Hold('이 사이트는 이용규칙상 자동 응모를 하지 않아요. 직접 응모해 주세요.');
  }
  final direct = formAddress(event['directUrl']?.toString() ?? '');
  if (direct != null) return direct;
  final links = formLinks(event);
  if (links.length > 1) throw const Hold('응모 폼이 여러 개라 고르지 않았어요. 직접 응모해 주세요.');
  if (links.isEmpty) throw const Hold('구글폼·네이버폼 응모 주소를 찾지 못했어요. 직접 응모해 주세요.');
  return links.single;
}

String _clean(Object? text) => (text ?? '')
    .toString()
    .split(RegExp(r'\s+'))
    .where((s) => s.isNotEmpty)
    .join(' ');

/// The balanced JSON array starting at [start], like Python's raw_decode.
String _jsonArray(String text, int start) {
  var depth = 0;
  var quoted = false;
  for (var i = start; i < text.length; i++) {
    final c = text[i];
    if (quoted) {
      if (c == '\\') {
        i++;
      } else if (c == '"') {
        quoted = false;
      }
    } else if (c == '"') {
      quoted = true;
    } else if (c == '[') {
      depth++;
    } else if (c == ']' && --depth == 0) {
      return text.substring(start, i + 1);
    }
  }
  throw const FormatException();
}

EntryForm parseGoogle(String html, String url) {
  final marker = RegExp(r'\bFB_PUBLIC_LOAD_DATA_\s*=\s*').firstMatch(html);
  if (marker == null)
    throw Hold(
      html.contains('accounts.google.com')
          ? '로그인이 필요한 폼이에요. 직접 응모해 주세요.'
          : '폼 문항을 읽지 못했어요.',
    );
  final List root;
  try {
    root = jsonDecode(_jsonArray(html, marker.end)) as List;
  } catch (_) {
    throw const Hold('폼 문항을 읽지 못했어요.');
  }
  final data = root[1] as List;
  final settings = data.length > 10 && data[10] is List ? data[10] as List : [];
  final email = settings.length > 6 && settings[6] is int ? settings[6] : 1;
  if (email == 2) throw const Hold('구글 로그인으로 확인하는 폼이에요. 직접 응모해 주세요.');
  final questions = <EntryQuestion>[];
  var page = 0;
  for (final q in (data[1] as List?) ?? []) {
    final code = q[3];
    if (code == 8) {
      page++;
      continue;
    }
    if ([6, 11, 12].contains(code)) continue;
    final title = _clean(q[1]);
    final fields = q.length > 4 && q[4] is List ? q[4] as List : [];
    bool req(List f) =>
        f.length > 2 && f[2] == 1 || f.length > 2 && f[2] == true;
    if (fields.length != 1 || ![0, 1, 2, 3, 4].contains(code)) {
      questions.add(
        EntryQuestion(
          id: '',
          title: title,
          kind: Kind.manual,
          required: fields.any((f) => f is List && req(f)),
          page: page,
        ),
      );
      continue;
    }
    final row = fields[0] as List;
    final options = [2, 3, 4].contains(code) && row.length > 1 && row[1] is List
        ? [
            for (final v in row[1] as List)
              if (v is List && v.isNotEmpty && v[0] is String && v[0] != '')
                v[0] as String,
          ].take(60).toList()
        : <String>[];
    var kind = code < 2
        ? Kind.text
        : code == 4
        ? Kind.multi
        : Kind.choice;
    if (kind != Kind.text &&
        _consent.hasMatch(title + options.join(' ')) &&
        options.any((o) => _consent.hasMatch(o) && !_refuse.hasMatch(o)))
      kind = Kind.consent;
    questions.add(
      EntryQuestion(
        id: row[0].toString(),
        title: title,
        kind: kind,
        required: req(row),
        options: options,
        page: page,
      ),
    );
  }
  return EntryForm(
    url: url,
    title: _clean(data.length > 8 ? data[8] : '').isEmpty
        ? '설문'
        : _clean(data[8]),
    questions: questions,
    emailField: email == 3,
    captcha: _captcha.hasMatch(html),
  );
}

EntryForm parseNaver(Json obj, String url) {
  if (obj['restricted'] == true ||
      (obj['options'] is Map && obj['options']['allowAnonymous'] == false))
    throw const Hold('로그인이 필요한 네이버폼이에요. 직접 응모해 주세요.');
  if (obj['status'] != 'IN_PROGRESS') throw const Hold('응답을 받고 있지 않은 폼이에요.');
  final questions = <EntryQuestion>[];
  var page = 0;
  for (final group in (obj['pages'] as List?) ?? []) {
    page++;
    for (final q in (group['questions'] as List?) ?? []) {
      final type = q['type'];
      final id = q['id'];
      final text = type == 'SHORT_TEXT' || type == 'LONG_TEXT';
      questions.add(
        EntryQuestion(
          id: id is int && id > 0 ? '$id' : '',
          title: _clean(q['title']),
          // The page helper fills only text boxes. Choices stay with the user.
          kind: text && id is int && id > 0 ? Kind.text : Kind.manual,
          required: q['options'] is Map && q['options']['required'] == true,
          page: page,
          type: text ? type : '',
        ),
      );
    }
  }
  return EntryForm(
    url: url,
    title: _clean(obj['title']).isEmpty ? '네이버폼' : _clean(obj['title']),
    questions: questions,
    naver: true,
  );
}

typedef Fetch = Future<(Uri, String)> Function(Uri url, {String? body});

Future<(Uri, String)> httpFetch(Uri url, {String? body}) async {
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 10);
  try {
    final req = body == null
        ? await client.getUrl(url)
        : await client.postUrl(url);
    req.headers.set('User-Agent', 'LuckBunny/1.0');
    if (body != null) {
      req.headers.contentType = ContentType(
        'application',
        'x-www-form-urlencoded',
        charset: 'utf-8',
      );
      req.write(body);
    }
    final res = await req.close().timeout(const Duration(seconds: 15));
    if (res.statusCode == 401 || res.statusCode == 403)
      throw const Hold('로그인이 필요한 폼이에요. 직접 응모해 주세요.');
    if (res.statusCode >= 400) throw Hold('폼이 요청을 받지 않았어요(${res.statusCode}).');
    final bytes = <int>[];
    await for (final chunk in res) {
      bytes.addAll(chunk);
      if (bytes.length > 3000000) throw const Hold('응답이 너무 커서 읽지 못했어요.');
    }
    final last = res.redirects.isEmpty
        ? url
        : url.resolveUri(res.redirects.last.location);
    return (last, utf8.decode(bytes, allowMalformed: true));
  } on Hold {
    rethrow;
  } catch (_) {
    throw const Hold('폼을 열지 못했어요. 인터넷 연결을 확인해 주세요.');
  } finally {
    client.close(force: true);
  }
}

Future<EntryForm> loadForm(Json event, {Fetch fetch = httpFetch}) async {
  var url = entryUrl(event);
  var host = Uri.parse(url).host;
  if (host == 'forms.gle' || host == 'naver.me') {
    final (last, _) = await fetch(Uri.parse(url));
    final resolved = formAddress(
      last.toString().split('?').first,
      short: false,
    );
    if (resolved == null) throw const Hold('단축 링크가 공개 폼으로 이어지지 않아요.');
    url = resolved;
    host = Uri.parse(url).host;
  }
  if (host == 'form.naver.com') {
    final id = url.split('/').last;
    final (_, body) = await fetch(
      Uri.parse('https://survey-api.naver.com/api/form/surveys/$id/access'),
    );
    try {
      return parseNaver(jsonDecode(body) as Json, url);
    } on Hold {
      rethrow;
    } catch (_) {
      throw const Hold('네이버폼 문항을 읽지 못했어요.');
    }
  }
  final (last, html) = await fetch(Uri.parse(url));
  if (last.host == 'accounts.google.com')
    throw const Hold('로그인이 필요한 폼이에요. 직접 응모해 주세요.');
  return parseGoogle(html, url);
}

/// Validate answers against the form. Answers map question id to a String or
/// a List<String> for checkboxes.
(List<(String, String)>, List<String>) _pairs(
  EntryForm form,
  Map<String, Object> answers,
  bool consent,
) {
  final pairs = <(String, String)>[];
  final missing = <String>[];
  for (final q in form.questions) {
    if (q.kind == Kind.manual) {
      if (q.required) missing.add(q.title);
      continue;
    }
    Object? value = answers[q.id];
    if (q.kind == Kind.consent) {
      // Agree only when the user ticked consent for this form.
      final yes = q.options.where(
        (o) => _consent.hasMatch(o) && !_refuse.hasMatch(o),
      );
      value = consent && yes.isNotEmpty ? yes.first : '';
    }
    final values = [
      for (final v in value is List ? value : [value])
        if (v is String && v.trim().isNotEmpty) v.trim(),
    ];
    if (values.any((v) => v.length > 1000) ||
        (q.kind != Kind.multi && values.length > 1))
      throw const CloudError('답변 길이나 형식을 확인하세요.');
    if (q.kind != Kind.text && values.any((v) => !q.options.contains(v)))
      throw CloudError('선택지에 없는 답변이 있어요: ${q.title}');
    if (values.isEmpty) {
      if (q.required) missing.add(q.title);
      continue;
    }
    pairs.addAll(values.map((v) => ('entry.${q.id}', v)));
  }
  return (pairs, missing);
}

String _encode(List<(String, String)> pairs) => pairs
    .map(
      (p) =>
          '${Uri.encodeQueryComponent(p.$1)}=${Uri.encodeQueryComponent(p.$2)}',
    )
    .join('&');

({String url, List<String> missing}) googlePrefill(
  EntryForm form,
  Map<String, Object> answers, {
  bool consent = false,
}) {
  final (pairs, missing) = _pairs(form, answers, consent);
  return (
    url: '${form.url}?${_encode([('usp', 'pp_url'), ...pairs])}',
    missing: missing,
  );
}

DateTime? _lastSubmit;
const submitGap = Duration(seconds: 20);

/// Direct submission. Only when the user turned it on and confirmed.
Future<void> googleSubmit(
  EntryForm form,
  Map<String, Object> answers, {
  required EntryProfile profile,
  bool consent = false,
  Fetch fetch = httpFetch,
  DateTime Function() now = DateTime.now,
  Future<void> Function(Duration) wait = Future.delayed,
}) async {
  if (!profile.autoSubmit) throw const Hold('내 정보에서 ‘바로 제출’을 켠 경우에만 자동 제출해요.');
  if (form.naver) throw const Hold('네이버폼은 직접 제출해 주세요.');
  if (form.captcha) throw const Hold('사람 확인(CAPTCHA)이 있는 폼이라 직접 제출해 주세요.');
  if (!RegExp(
    r'^https://docs\.google\.com/forms/d/e/[\w-]+/viewform$',
  ).hasMatch(form.url))
    throw const Hold('이 형식의 구글폼 주소는 직접 제출만 지원해요.');
  final (pairs, missing) = _pairs(form, answers, consent);
  if (missing.isNotEmpty)
    throw Hold('필수 문항이 비어 있어요: ${missing.take(3).join(', ')}');
  if (form.emailField) {
    if (profile['email'].isEmpty)
      throw const Hold('이메일을 수집하는 폼이에요. 내 정보에 이메일을 입력해 주세요.');
    pairs.add(('emailAddress', profile['email']));
  }
  final pages = form.questions.fold(0, (m, q) => q.page > m ? q.page : m);
  pairs.add(('pageHistory', [for (var i = 0; i <= pages; i++) i].join(',')));
  final last = _lastSubmit;
  if (last != null) {
    final left = submitGap - now().difference(last);
    if (left > Duration.zero) await wait(left);
  }
  _lastSubmit = now();
  final (_, html) = await fetch(
    Uri.parse(form.url.replaceFirst(RegExp(r'viewform$'), 'formResponse')),
    body: _encode(pairs),
  );
  if (_captcha.hasMatch(html) || html.contains('FB_PUBLIC_LOAD_DATA_'))
    throw const Hold('제출이 완료되지 않았어요. 폼을 열어 직접 확인해 주세요.');
}

/// Payload for the Android page helper. Text boxes only, at most 12.
Json naverPayload(EntryForm form, Map<String, Object> answers) {
  final rows = <Json>[];
  final seen = <String>{};
  for (final q in form.questions) {
    final answer = answers[q.id];
    if (q.kind != Kind.text || answer is! String || answer.trim().isEmpty)
      continue;
    if (q.title.isEmpty || !seen.add(q.title)) continue;
    if (answer.trim().runes.length > 1000)
      throw const CloudError('답변은 1,000자까지 입력할 수 있어요.');
    if (q.type == 'SHORT_TEXT' && answer.contains(RegExp(r'[\r\n]'))) continue;
    rows.add({
      'question': q.title,
      'answer': answer.trim(),
      'page': q.page,
      'type': q.type,
      'qid': q.id,
    });
    if (rows.length == 12) break;
  }
  if (rows.isEmpty) throw const Hold('채울 답변이 없어요. 폼에서 직접 입력해 주세요.');
  return {'url': form.url, 'rows': rows, 'personal': true};
}
