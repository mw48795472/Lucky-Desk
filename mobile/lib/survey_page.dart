import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'cloud.dart';
import 'proof_links.dart';
import 'proof_page.dart';
import 'survey.dart';
import 'survey_workspace.dart';

typedef SurveyRequest = Future<Json> Function(String action, Json fields);

enum _Open { original, google, naver }

class SurveyPage extends StatefulWidget {
  final Json event;
  final SurveyRequest request;
  // Opening an independent account page never passes values into the draft.
  final Future<bool> Function(BuildContext)? profile;
  final bool importSingleLink;
  final Future<void> Function(BuildContext, String) open;
  const SurveyPage({
    super.key,
    required this.event,
    required this.request,
    this.importSingleLink = false,
    this.profile,
    required this.open,
  });

  @override
  State<SurveyPage> createState() => _SurveyPageState();
}

class _SurveyPageState extends State<SurveyPage> {
  final url = TextEditingController();
  final entries = <Answer>[];
  late final links = formLinks(widget.event);
  int? rev;
  Json saved = {'url': '', 'answers': []};
  List<Json> questions = [];
  String canonical = '', title = '';
  String? error;
  bool busy = false, loading = false, consent = false, dirty = false;
  Answer? current;

  @override
  void initState() {
    super.initState();
    url.text = links.firstOrNull ?? '';
    entries.add(Answer()..context = excerpt);
    select(entries.first);
    load(importSingleLink: widget.importSingleLink);
  }

  @override
  void dispose() {
    url.dispose();
    super.dispose();
  }

  String get excerpt {
    final text = [
      widget.event['title'],
      widget.event['steps'],
    ].whereType<String>().where((s) => !sensitive(s)).join(' · ');
    return String.fromCharCodes(text.runes.take(350));
  }

  Future<bool> confirm(String message, String action) async {
    return await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            content: SingleChildScrollView(child: SelectableText(message)),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('취소'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: Text(action),
              ),
            ],
          ),
        ) ??
        false;
  }

  Future<Json> request(String action, Json fields) async {
    setState(() => loading = true);
    try {
      return await widget.request(action, fields);
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> run(Future<void> Function() action) async {
    if (!mounted || busy) return;
    setState(() {
      busy = true;
      error = null;
    });
    try {
      await action();
    } on CloudError catch (e) {
      if (!mounted) return;
      if (e.status == 401) {
        Navigator.pop(context, true);
        return;
      }
      error = e.status == 409
          ? '다른 기기에서 수정한 답변이 있습니다. 작성한 내용을 복사하고 새로고침하세요.'
          : e.message;
    } catch (_) {
      error = '설문을 처리하지 못했습니다. 연결과 주소를 확인하세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void select(Answer answer) {
    current = answer;
    consent = false;
  }

  void apply(Json result) {
    final document = result['document'] as Json;
    final address = document['url'] as String;
    if (address.isNotEmpty && formAddress(address, short: false) != address)
      throw const CloudError('저장된 설문 주소를 확인하세요.');
    final rows = (document['answers'] as List)
        .cast<Json>()
        .map(
          (r) => Answer(
            question: r['question'] as String,
            answer: r['answer'] as String,
            field: r['field'] as String,
          )..context = excerpt,
        )
        .toList();
    rev = result['rev'] as int;
    saved = document;
    canonical = address;
    url.text = address.isEmpty ? links.firstOrNull ?? '' : address;
    questions = [];
    title = '';
    entries
      ..clear()
      ..addAll(rows);
    if (entries.isEmpty) entries.add(Answer()..context = excerpt);
    select(entries.first);
    dirty = false;
  }

  bool get hasEdits => dirty || entries.any((e) => e.notes.isNotEmpty);

  Future<void> load({bool importSingleLink = false}) async {
    if (hasEdits &&
        !await confirm('저장하지 않은 답변과 내 의견을 지우고 웹 저장본을 불러올까요?', '새로고침'))
      return;
    await run(() async {
      final response = await request('load', {});
      if (!mounted) return;
      apply(response);
      if (importSingleLink && links.length == 1 && canonical.isEmpty) {
        await read();
      }
    });
  }

  Future<void> read() async {
    final link = formAddress(url.text);
    if (link == null)
      throw const CloudError('구글폼이나 네이버폼 링크를 확인하세요. 문항을 직접 입력해도 됩니다.');
    final response = await request('read', {'url': link});
    if (!mounted) return;
    final address = response['url'] as String;
    if (formAddress(address, short: false) != address)
      throw const CloudError('설문 주소를 확인하세요.');
    final rows = (response['questions'] as List).cast<Json>();
    final imported = <Answer>[];
    final remaining = entries.where((e) => !e.blank).toList();
    final different = canonical != address;
    if (different &&
        remaining.isNotEmpty &&
        canonical.isNotEmpty &&
        !await confirm('설문을 바꾸면 기존 답변이 직접 입력 문항으로 남습니다. 계속할까요?', '불러오기'))
      return;
    if (!mounted) return;
    for (final row in rows) {
      final text = row['title'] as String;
      if (row['kind'] != 'text' || sensitive(text) || text.trim().isEmpty)
        continue;
      final field = row['field'] as String? ?? '';
      final found = remaining.indexWhere(
        (old) => !different && old.field == field && old.question == text,
      );
      imported.add(
        found < 0
            ? (Answer(question: text, field: field)..context = excerpt)
            : remaining.removeAt(found),
      );
    }
    for (final old in remaining) {
      if (old.field.isNotEmpty) {
        old.field = '';
        dirty = true;
      }
    }
    entries
      ..clear()
      ..addAll(imported)
      ..addAll(remaining);
    if (entries.isEmpty) entries.add(Answer()..context = excerpt);
    questions = rows;
    title = response['title'] as String;
    canonical = address;
    url.text = address;
    if ((saved['answers'] as List).isNotEmpty && different) dirty = true;
    select(entries.first);
    if (imported.isEmpty) error = '불러올 서술형 문항이 없습니다. 선택과 동의 항목은 원본에서 직접 작성하세요.';
  }

  Future<void> draft() => run(() async {
    final entry = current!;
    final fields = entry.forDraft(consent);
    consent = false;
    final response = await request('draft', fields);
    if (!mounted) return;
    final value = response['draft'] as String;
    if (value.trim().isEmpty || value.runes.length > 1000 || sensitive(value))
      throw const CloudError('초안을 확인할 수 없습니다. 직접 답변을 입력하세요.');
    final use = await confirm(
      'AI 초안\n\n$value\n\n내 의견과 맞는지 확인해 주세요. 적용하면 지금 작성한 답변이 바뀝니다.',
      '답변에 적용',
    );
    if (!mounted || !use) return;
    entry.answer = value;
    applied++;
    dirty = true;
  });

  Future<void> save({bool clear = false}) async {
    if (rev == null) return;
    if (clear && !await confirm('저장된 설문 답변과 작성 중인 내용을 모두 삭제할까요?', '모두 삭제'))
      return;
    await run(() async {
      final doc = clear ? documentFor('', []) : documentFor(canonical, entries);
      if (!clear &&
          (doc['answers'] as List).isEmpty &&
          (saved['answers'] as List).isNotEmpty &&
          !await confirm('웹에 남은 마지막 답변도 삭제할까요?', '삭제하고 저장'))
        return;
      if (!mounted) return;
      final response = await request('save', {'rev': rev, 'document': doc});
      if (!mounted) return;
      if (clear) {
        apply(response);
      } else {
        final result = response['document'] as Json;
        rev = response['rev'] as int;
        saved = result;
        dirty = false;
      }
      notify(
        clear
            ? '설문 답변을 삭제했습니다.'
            : '답변 ${(saved['answers'] as List).length}개를 웹에 저장했습니다.',
      );
    });
  }

  void notify(String message) {
    if (!mounted) return;
    final room =
        MediaQuery.sizeOf(context).height -
        MediaQuery.viewInsetsOf(context).bottom;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        behavior: SnackBarBehavior.floating,
        margin: EdgeInsets.fromLTRB(16, 0, 16, room > 260 ? 80 : 8),
      ),
    );
  }

  Future<void> copy(String value) async {
    try {
      await Clipboard.setData(ClipboardData(text: value));
      notify('답변을 복사했습니다.');
    } catch (_) {
      notify('텍스트를 길게 눌러 복사하세요.');
    }
  }

  Future<void> review() => run(() async {
    if (dirty || rev == null) throw const CloudError('먼저 변경한 답변을 저장하세요.');
    final ready = await request('prepare', {'rev': rev});
    if (!mounted) return;
    final prefill = reviewedPrefill(ready, saved);
    final naver = formAddress(url.text) == saved['url']
        ? reviewedNaver(ready, saved)
        : null;
    final matched = (naver?['rows'] as List?)
        ?.map((row) => row['question'])
        .toSet();
    final original =
        formAddress(saved['url'], short: false) ?? links.firstOrNull;
    final rows = (saved['answers'] as List).cast<Json>();
    final chosen = await showDialog<_Open>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('저장한 답변 검토'),
        content: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              if (matched != null)
                Text(
                  '자동 입력 대상 ${matched.length}개\n네이버폼에서 해당 문항의 빈칸에만 답변을 넣습니다. 입력한 내용은 네이버에서 볼 수 있습니다. 다음 페이지 이동과 최종 제출은 직접 해 주세요.',
                )
              else
                Text(
                  prefill == null
                      ? '답변을 복사해 원본에 붙여 넣으세요.'
                      : '자동 입력 ${ready['filled']}개 · 직접 입력 ${ready['unfilled']}개\n자동 입력을 선택하면 답변이 URL로 Google에 전송되고 방문 기록에 남을 수 있습니다.',
                ),
              for (final row in rows) ...[
                const Divider(),
                if (matched != null)
                  Text(
                    matched.contains(row['question']) ? '자동 입력 대상' : '직접 입력',
                  ),
                Text(
                  row['question'],
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
                SelectableText(row['answer']),
                TextButton.icon(
                  onPressed: () => copy(row['answer']),
                  icon: const Icon(Icons.copy),
                  label: const Text('복사'),
                ),
              ],
              const Text('원본에서 직접 제출한 뒤 응모 완료를 기록하세요.'),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('돌아가서 수정'),
          ),
          if (original != null)
            OutlinedButton(
              onPressed: () => Navigator.pop(ctx, _Open.original),
              child: const Text('원본 열기'),
            ),
          if (prefill != null)
            FilledButton(
              onPressed: () => Navigator.pop(ctx, _Open.google),
              child: const Text('자동 입력으로 열기'),
            ),
          if (naver != null)
            FilledButton(
              onPressed: () => Navigator.pop(ctx, _Open.naver),
              child: const Text('네이버폼에 자동 입력'),
            ),
        ],
      ),
    );
    if (!mounted || chosen == null) return;
    if (chosen == _Open.naver) {
      try {
        await const MethodChannel(
          'app.luckbunny/browser',
        ).invokeMethod<void>('naver', naver);
      } catch (_) {
        throw const CloudError('네이버폼을 열지 못했습니다. 답변을 복사해 원본에 붙여 넣으세요.');
      }
      return;
    }
    await widget.open(context, chosen == _Open.google ? prefill! : original!);
  });

  int applied = 0;
  Widget entryField(
    String label,
    String text,
    int limit,
    ValueChanged<String> onChange, {
    int lines = 2,
  }) => TextFormField(
    key: ValueKey((current, label, applied)),
    initialValue: text,
    maxLength: limit,
    enabled: !busy,
    minLines: lines,
    maxLines: lines + 3,
    decoration: InputDecoration(labelText: label, alignLabelWithHint: true),
    onChanged: (value) => setState(() {
      onChange(value);
      if (label != '답변') consent = false;
    }),
  );

  void remove(Answer entry) {
    setState(() {
      if (entry.answer.trim().isNotEmpty) dirty = true;
      entries.remove(entry);
      if (entries.isEmpty) entries.add(Answer()..context = excerpt);
      select(entries.first);
    });
  }

  Widget editor(Answer entry) {
    final count = entries.where((e) => e.answer.trim().isNotEmpty).length;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 14),
        Text(
          '작성한 답변 $count개 / 최대 12개',
          style: Theme.of(context).textTheme.titleMedium,
        ),
        DropdownButton<Answer>(
          isExpanded: true,
          value: entry,
          items: [
            for (final (i, e) in entries.indexed)
              DropdownMenuItem(
                value: e,
                child: Text(
                  '${i + 1}. ${e.question.isEmpty ? '직접 입력' : e.question}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
          ],
          onChanged: busy ? null : (value) => setState(() => select(value!)),
        ),
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          children: [
            TextButton.icon(
              onPressed: !busy && count < 12
                  ? () => setState(() {
                      final next = Answer()..context = excerpt;
                      entries.add(next);
                      select(next);
                    })
                  : null,
              icon: const Icon(Icons.add),
              label: const Text('문항 추가'),
            ),
            TextButton.icon(
              onPressed: busy ? null : () => remove(entry),
              icon: const Icon(Icons.remove_circle_outline),
              label: const Text('문항 삭제'),
            ),
          ],
        ),
        entryField('문항', entry.question, 600, (v) {
          if (entry.answer.trim().isNotEmpty) dirty = true;
          entry.question = v;
          entry.field = '';
        }),
        ExpansionTile(
          key: ValueKey(entry),
          initiallyExpanded:
              MediaQuery.sizeOf(context).width >= 760 &&
              entry.question.isNotEmpty &&
              entry.answer.isEmpty,
          tilePadding: EdgeInsets.zero,
          maintainState: true,
          leading: const Icon(Icons.auto_awesome),
          title: const Text('AI 초안 작성'),
          children: [
            entryField(
              '참고할 공지 내용',
              entry.context,
              350,
              (v) => entry.context = v,
            ),
            entryField('내 의견', entry.notes, 500, (v) => entry.notes = v),
            const Align(
              alignment: Alignment.centerLeft,
              child: Text('전하고 싶은 내용을 적으면 자연스러운 한국어로 다듬어 드려요.'),
            ),
            CheckboxListTile(
              value: consent,
              onChanged: busy
                  ? null
                  : (v) => setState(() => consent = v == true),
              controlAffinity: ListTileControlAffinity.leading,
              contentPadding: EdgeInsets.zero,
              title: const Text(
                '문항, 참고 내용, 내 의견을 Vercel AI Gateway를 통해 NVIDIA에 보내는 데 동의합니다. 모델 개선을 위해 보관될 수 있으니 개인정보는 제외하세요.',
                style: TextStyle(fontSize: 14),
              ),
            ),
            OutlinedButton(
              onPressed:
                  !busy &&
                      consent &&
                      entry.question.trim().isNotEmpty &&
                      entry.notes.trim().isNotEmpty
                  ? draft
                  : null,
              child: const Text('초안 미리보기'),
            ),
          ],
        ),
        const SizedBox(height: 14),
        entryField('답변', entry.answer, 1000, (v) {
          dirty = true;
          entry.answer = v;
        }, lines: 4),
        Wrap(
          alignment: WrapAlignment.end,
          children: [
            TextButton.icon(
              onPressed: entry.answer.trim().isEmpty
                  ? null
                  : () => copy(entry.answer),
              icon: const Icon(Icons.copy),
              label: const Text('답변 복사'),
            ),
          ],
        ),
        const Text(
          '개인정보와 동의 항목은 원본에서 작성하세요. 저장하면 문항과 답변, 설문 주소만 웹과 공유합니다. 내 의견은 저장하지 않습니다.',
        ),
        if ((saved['answers'] as List).isNotEmpty)
          TextButton(
            onPressed: busy ? null : () => save(clear: true),
            child: const Text('설문 답변 모두 삭제'),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final changed = canonical.isNotEmpty && formAddress(url.text) != canonical;
    final canReview =
        rev != null &&
        !busy &&
        !dirty &&
        !changed &&
        (saved['answers'] as List).isNotEmpty;
    return PopScope(
      canPop: !hasEdits && !busy,
      onPopInvokedWithResult: (didPop, result) async {
        if (didPop || busy) return;
        if (await confirm('저장하지 않은 답변과 내 의견을 지우고 닫을까요?', '닫기') &&
            context.mounted)
          Navigator.pop(context);
      },
      child: Scaffold(
        appBar: AppBar(
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                '설문 답변',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              if (widget.event['title'] is String)
                Text(
                  widget.event['title'],
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
            ],
          ),
          actions: [
            if (widget.profile != null)
              TextButton(
                onPressed: busy
                    ? null
                    : () async {
                        final expired = await widget.profile!(context);
                        if (expired && context.mounted)
                          Navigator.pop(context, true);
                      },
                child: const Text('내 정보'),
              ),
            IconButton(
              onPressed: busy ? null : load,
              icon: const Icon(Icons.refresh),
              tooltip: '답변 새로고침',
            ),
          ],
        ),
        body: SafeArea(
          child: SurveyWorkspace(
            address: changed ? '' : canonical,
            openExternal: (address) => widget.open(context, address),
            editor: Column(
              children: [
                if (loading) const LinearProgressIndicator(),
                if (error != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 16,
                      vertical: 8,
                    ),
                    child: Semantics(
                      liveRegion: true,
                      child: Text(
                        error!,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  ),
                Expanded(
                  child: SingleChildScrollView(
                    keyboardDismissBehavior:
                        ScrollViewKeyboardDismissBehavior.onDrag,
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (MediaQuery.sizeOf(context).width >= 760) ...[
                          Text(
                            '초안',
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                          const SizedBox(height: 14),
                        ],
                        if (rev == null && !busy)
                          const Text(
                            '웹 저장본에 연결되지 않았습니다. 직접 작성한 답변은 복사하세요. 웹에 저장하려면 새로고침이 필요합니다.',
                          ),
                        TextField(
                          controller: url,
                          onChanged: (_) => setState(() {}),
                          enabled: !busy,
                          keyboardType: TextInputType.url,
                          decoration: InputDecoration(
                            labelText: '구글폼 또는 네이버폼 주소',
                            suffixIcon: links.length > 1
                                ? PopupMenuButton<String>(
                                    tooltip: '공지의 설문 링크',
                                    onSelected: (value) =>
                                        setState(() => url.text = value),
                                    itemBuilder: (_) => [
                                      for (final link in links)
                                        PopupMenuItem(
                                          value: link,
                                          child: Text(link),
                                        ),
                                    ],
                                  )
                                : null,
                          ),
                        ),
                        if (changed) const Text('주소를 바꿨습니다. 문항을 다시 불러와 주세요.'),
                        const SizedBox(height: 6),
                        Wrap(
                          alignment: WrapAlignment.spaceBetween,
                          children: [
                            FilledButton.tonalIcon(
                              onPressed: busy ? null : () => run(read),
                              icon: const Icon(
                                Icons.download_outlined,
                                size: 18,
                              ),
                              label: const Text('문항 불러오기'),
                            ),
                            TextButton(
                              onPressed: busy
                                  ? null
                                  : () {
                                      final address = formAddress(url.text);
                                      if (address != null)
                                        widget.open(context, address);
                                      else
                                        setState(
                                          () => error = '공개 설문 주소를 확인하세요.',
                                        );
                                    },
                              child: const Text('원본 열기'),
                            ),
                          ],
                        ),
                        if (isProofEvent(widget.event) ||
                            questions.any(
                              (q) => isProofEvent(q) || q['type'] == 'file',
                            ))
                          OutlinedButton.icon(
                            onPressed: busy
                                ? null
                                : () => ProofPage.show(context, {
                                    ...widget.event,
                                    if (formAddress(url.text)
                                        case final String link)
                                      'directUrl': link,
                                  }, widget.open),
                            icon: const Icon(Icons.screenshot_outlined),
                            label: const Text('구독 인증 캡처'),
                          ),
                        if (questions.isNotEmpty)
                          ExpansionTile(
                            tilePadding: EdgeInsets.zero,
                            title: Text('전체 ${questions.length}문항 보기'),
                            subtitle: Text(title),
                            children: [
                              for (final row in questions)
                                ListTile(
                                  contentPadding: EdgeInsets.zero,
                                  title: Text(row['title']),
                                  subtitle: Text(
                                    [
                                      '${row['page']}쪽',
                                      if (row['required'] == true) '필수',
                                      if (row['kind'] == 'text' &&
                                          !sensitive(row['title']))
                                        '서술형'
                                      else
                                        '직접 응답',
                                      ...(row['options'] as List)
                                          .cast<String>(),
                                    ].join(' · '),
                                  ),
                                ),
                            ],
                          ),
                        if (current != null) editor(current!),
                        const SizedBox(height: 8),
                        const Text('원본에서 직접 제출한 뒤 응모 완료를 기록하세요.'),
                      ],
                    ),
                  ),
                ),
                if (rev != null && MediaQuery.viewInsetsOf(context).bottom == 0)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 10),
                    child: Row(
                      children: [
                        Expanded(
                          child: FilledButton(
                            onPressed: !busy && dirty && !changed
                                ? () => save()
                                : null,
                            child: const Text('웹에 답변 저장'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: OutlinedButton(
                            onPressed: canReview ? review : null,
                            child: const Text('저장본 검토'),
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
