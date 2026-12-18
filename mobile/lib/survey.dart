import 'dart:convert';
import 'cloud.dart';

final _google = RegExp(r'^/forms/d/(?:e/)?[\w-]{12,180}/viewform$');
final _naver = RegExp(r'^/response/[\w-]{5,100}$');
final _short = RegExp(r'^/[\w-]{5,100}$');
final _numeric = RegExp(r'^[1-9][0-9]{0,9}$');
final _private = RegExp(
  r'개인정보|동의|성명|성함|이름|연락처|전화|휴대폰|핸드폰|휴대번호|생년|생일|거주지|우편번호|'
  r'이메일|메일주소|계좌|아이디|인증번호|비밀번호|비번|성별|연령|주민번호|주민등록|'
  r'경품수령|수령인|주소|나이|배송지|학번|닉네임|계정|본인확인|본인인증|여권|카드번호|'
  r'카카오톡|카톡|소속|직장명|학교명|차량번호|개인식별|서명|메일을|메신저id|'
  r'email|password|phone|fullname|firstname|lastname|yourname|username|nickname|^name$|'
  r'consent|address|mobile|birth|gender|^age$|postcode|zipcode|passport|accountnumber|'
  r'creditcard|socialsecurity|personalinfo|userid|contactnumber|^id$|^연락$',
  caseSensitive: false,
);
final _personal = RegExp(
  r'@|:\s*/\s*/|www\.|(?:[a-z0-9-]+\.)+(?:com|net|org|kr|me|io|app|co|gle|info|ly|link)\b|'
  r'(?:\d[\s().+_-]*){8}|(?:010|011|016|017|018|019)[\s()_.*xX\d-]{7,}|'
  r'[가-힣]+(?:대로|로|길)\s*\d+(?:번길|번지|\s|$)|\d+동\s*\d+호|'
  r'\b(?:name|age|tel|dob|ssn|id|otp)\b',
  caseSensitive: false,
);
bool sensitive(String text) =>
    _personal.hasMatch(text) ||
    _private.hasMatch(text.replaceAll(RegExp(r'[^가-힣A-Za-z0-9]'), ''));

/// Restrict imports to form pages. Discard all pre-existing query answers.
String? formAddress(String input, {bool short = true}) {
  final raw = input.trim();
  if (raw.length > 2048 || RegExp(r'[\x00-\x1f\x7f\\]').hasMatch(raw))
    return null;
  final uri = Uri.tryParse(raw);
  if (uri == null ||
      uri.scheme != 'https' ||
      uri.authority != uri.host ||
      uri.userInfo.isNotEmpty ||
      raw.split(RegExp(r'[?#]')).first != 'https://${uri.host}${uri.path}')
    return null;
  final path = uri.path
      .replaceFirst(RegExp(r'^/forms/u/\d+/'), '/forms/')
      .replaceFirst(RegExp(r'/$'), '');
  final allowed = switch (uri.host) {
    'docs.google.com' => _google.hasMatch(path),
    'form.naver.com' => _naver.hasMatch(path),
    'forms.gle' || 'naver.me' => short && _short.hasMatch(path),
    _ => false,
  };
  return allowed ? 'https://${uri.host}$path' : null;
}

List<String> formLinks(Json event) {
  final found = <String>{};
  final links = RegExp(r'''https://[^\s<>"'\[\]{}()]+''', caseSensitive: false);
  for (final key in [
    'directUrl',
    'url',
    'steps',
    'details',
    'description',
    'title',
    'relatedLinks',
  ]) {
    for (final link in links.allMatches(event[key]?.toString() ?? '')) {
      final address = formAddress(
        link[0]!.replaceFirst(RegExp(r'[,.;!？。、]+$'), ''),
      );
      if (address != null) found.add(address);
    }
  }
  return found.toList();
}

/// A post and its linked survey may be on different platforms.
Set<String> eventPlatforms(Json event) {
  final raw = event['platform'];
  final names = <String>{};
  if (raw is String && raw.trim().isNotEmpty) {
    names.add(switch (raw.replaceAll(' ', '').toLowerCase()) {
      '네이버폼' || 'naverform' || 'naverforms' => '네이버폼',
      '구글폼' || 'googleform' || 'googleforms' => '구글폼',
      _ => raw.trim(),
    });
  }
  for (final address in formLinks(event)) {
    final host = Uri.parse(address).host;
    if (host == 'form.naver.com') names.add('네이버폼');
    if (host == 'docs.google.com' || host == 'forms.gle') names.add('구글폼');
  }
  return names;
}

/// Local notes and context are never part of the saved document.
class Answer {
  String question, answer, field;
  String notes = '', context = '';
  Answer({this.question = '', this.answer = '', this.field = ''});
  bool get blank =>
      question.trim().isEmpty && answer.trim().isEmpty && notes.trim().isEmpty;

  Json forDraft(bool consent) {
    if (!consent) throw const CloudError('AI에 보낼 항목을 확인하고 동의해 주세요.');
    if (question.trim().isEmpty || notes.trim().isEmpty)
      throw const CloudError('문항과 내 의견을 입력하세요.');
    if (question.runes.length > 600 ||
        notes.runes.length > 500 ||
        context.runes.length > 350)
      throw const CloudError('문항, 내 의견 또는 참고 내용이 너무 깁니다.');
    if ([question, notes, context].any(sensitive))
      throw const CloudError('개인정보·동의 문항과 링크는 제외하세요.');
    return {
      'question': question.trim(),
      'notes': notes.trim(),
      'context': context.trim(),
      'consent': true,
    };
  }
}

Json documentFor(String url, Iterable<Answer> entries) {
  final rows = <Json>[];
  final keys = <String>{};
  for (final entry in entries) {
    final q = entry.question.trim(), a = entry.answer.trim(), f = entry.field;
    if (a.isEmpty) continue;
    if (q.isEmpty) throw const CloudError('답변에 해당하는 문항을 입력하세요.');
    if (q.runes.length > 600 || a.runes.length > 1000)
      throw const CloudError('문항은 600자, 답변은 1,000자까지 저장할 수 있습니다.');
    if (sensitive(q) || sensitive(a))
      throw const CloudError('개인정보·동의 문항이나 연락처, 링크를 제외한 후 저장하세요.');
    if (!keys.add(f.isEmpty ? 'manual:$q' : 'entry:$f'))
      throw const CloudError('중복 문항을 하나로 합쳐 주세요.');
    if (f.isNotEmpty &&
        (!_numeric.hasMatch(f) || !url.startsWith('https://docs.google.com/')))
      throw const CloudError('설문 문항을 다시 불러오세요.');
    rows.add({'question': q, 'answer': a, 'field': f});
  }
  if (rows.length > 12) throw const CloudError('이벤트당 최대 12개까지 답변을 저장할 수 있습니다.');
  final doc = {'url': rows.isEmpty ? '' : url, 'answers': rows};
  if (url.isNotEmpty && formAddress(url, short: false) != url)
    throw const CloudError('공개 설문 주소를 확인하세요.');
  if (utf8.encode(jsonEncode(doc)).length > 12 * 1024)
    throw const CloudError('저장 용량 12KB를 초과했습니다. 답변을 줄여 주세요.');
  return doc;
}

/// Do not open arbitrary URLs or include answers not found in the reviewed version.
String? reviewedPrefill(Json prepared, Json saved) {
  final url = prepared['url'];
  if (prepared['mode'] != 'prefill' ||
      url is! String ||
      url.length > 7500 ||
      !url.startsWith('https://docs.google.com/forms/'))
    return null;
  final uri = Uri.tryParse(url);
  if (uri == null ||
      uri.hasFragment ||
      formAddress(url.split('?').first, short: false) != saved['url'] ||
      saved['url'] == null ||
      url.split('?').first != saved['url'])
    return null;
  final query = uri.queryParametersAll;
  if (query['usp']?.singleOrNull != 'pp_url' ||
      query.length < 2 ||
      query.length - 1 != prepared['filled'])
    return null;
  final rows = (saved['answers'] as List).cast<Json>();
  for (final pair in query.entries) {
    if (pair.key == 'usp') continue;
    if (!pair.key.startsWith('entry.') ||
        !_numeric.hasMatch(pair.key.substring(6)) ||
        pair.value.length != 1)
      return null;
    if (!rows.any(
      (r) =>
          r['answer'] == pair.value.single && 'entry.${r['field']}' == pair.key,
    ))
      return null;
  }
  return url;
}

/// Build a new payload from the reviewed save, never from server answer text.
/// An ambiguous match leaves the original link and manual copy available.
Json? reviewedNaver(Json prepared, Json saved) {
  final url = prepared['url'],
      matches = prepared['matches'],
      answers = saved['answers'];
  if (prepared['mode'] != 'naver' ||
      url is! String ||
      url != saved['url'] ||
      !url.startsWith('https://form.naver.com/response/') ||
      formAddress(url, short: false) != url ||
      matches is! List ||
      matches.isEmpty ||
      answers is! List ||
      answers.length > 12 ||
      matches.length > answers.length)
    return null;
  final rows = <Json>[];
  final ids = <String>{}, questions = <String>{};
  final seen = <int>{};
  for (final match in matches) {
    if (match is! Json) return null;
    final index = match['index'],
        page = match['page'],
        type = match['type'],
        qid = match['qid'];
    if (index is! int ||
        index < 0 ||
        index >= answers.length ||
        !seen.add(index) ||
        page is! int ||
        page < 1 ||
        (type != 'SHORT_TEXT' && type != 'LONG_TEXT') ||
        qid is! String ||
        !_numeric.hasMatch(qid) ||
        !ids.add(qid))
      return null;
    final item = answers[index];
    if (item is! Json || item['field'] != '') return null;
    final question = item['question'], answer = item['answer'];
    if (question is! String ||
        question.trim().isEmpty ||
        question != match['question'] ||
        !questions.add(question) ||
        answers.where((a) => a is Json && a['question'] == question).length !=
            1 ||
        question.runes.length > 600 ||
        sensitive(question) ||
        answer is! String ||
        answer.trim().isEmpty ||
        answer.runes.length > 1000 ||
        (type == 'SHORT_TEXT' &&
            answer.contains(RegExp(r'[\r\n\u2028\u2029]'))) ||
        sensitive(answer))
      return null;
    rows.add({
      'question': question,
      'answer': answer,
      'page': page,
      'type': type,
      'qid': qid,
    });
  }
  return {'url': url, 'rows': rows};
}
