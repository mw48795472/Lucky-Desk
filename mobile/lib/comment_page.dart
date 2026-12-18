import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'cloud.dart';
import 'comment_links.dart';
import 'proof_links.dart';
import 'proof_page.dart';
import 'comment_settings.dart';
import 'survey.dart' show sensitive;

enum CommentOutcome { expired, mark }

final _quiz = RegExp(r'퀴즈|정답|초성\s*맞|빈칸\s*맞|\bquiz\b', caseSensitive: false);

const _labels = {
  'follow': '팔로우',
  'like': '좋아요',
  'share': '공유',
  'comment': '댓글 작성',
  'tag': '친구 태그',
  'hashtag': '해시태그',
  'proof': '참여 인증',
  'form': '설문 제출',
};

class CommentPage extends StatefulWidget {
  final Cloud cloud;
  final Snapshot account;
  final Json event;
  final Future<void> Function(BuildContext, String) open;
  const CommentPage({
    super.key,
    required this.cloud,
    required this.account,
    required this.event,
    required this.open,
  });

  @override
  State<CommentPage> createState() => _CommentPageState();
}

class _CommentPageState extends State<CommentPage> {
  final source = TextEditingController(),
      url = TextEditingController(),
      text = TextEditingController();
  final topic = TextEditingController(),
      notes = TextEditingController(),
      interests = TextEditingController();
  final editorKey = GlobalKey();
  final checked = <String>{}, selected = <String>{};
  List<String> hashtags = [], friends = [], drafts = [];
  Map<String, String> tasks = {'comment': _labels['comment']!};
  String tone = commentTones.first, platform = '', kind = '';
  int mentions = 0;
  int? rev;
  bool busy = false,
      dirty = false,
      consent = false,
      emoji = false,
      conflict = false;
  String? error, notice;

  @override
  void initState() {
    super.initState();
    topic.text = commentTopic(widget.event['title'] ?? '');
    source.text = commentSource(widget.event);
    load();
  }

  @override
  void dispose() {
    for (final c in [url, text, source, topic, notes, interests]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<Json> call(String action, [Json fields = const {}]) =>
      widget.cloud.send('comment', {
        'action': action,
        if (action != 'prefs') 'id': widget.event['id'],
        ...fields,
      }, widget.account.key);

  Future<void> run(Future<void> Function() perform) async {
    if (!mounted || busy) return;
    if (rev != null) FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = notice = null;
      consent = false;
    });
    try {
      await perform();
    } on CloudError catch (e) {
      if (!mounted) return;
      if (e.status == 401) {
        Navigator.pop(context, CommentOutcome.expired);
        return;
      }
      if (e.status == 409) conflict = true;
      error = conflict
          ? '다른 기기에서 수정했습니다. 내 댓글을 복사한 후 최신 정보를 불러오세요.'
          : e.message;
    } catch (_) {
      error = '댓글을 처리하지 못했습니다. 연결과 입력 내용을 확인하세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<bool> confirm(String message, String label) async =>
      await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          content: Text(message),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(label),
            ),
          ],
        ),
      ) ??
      false;

  Future<void> leave([CommentOutcome? outcome]) async {
    if (busy) return;
    if (dirty && !await confirm('저장하지 않은 댓글과 참여 항목 변경을 버릴까요?', '나가기')) return;
    if (mounted) Navigator.pop(context, outcome);
  }

  String address(String raw) {
    if (raw.trim().isEmpty) return '';
    return postAddress(raw) ??
        (throw const CloudError('인스타그램 또는 페이스북 게시물의 HTTPS 주소를 입력하세요.'));
  }

  void apply(Json result, {bool initial = false}) {
    final doc = result['document'] as Json;
    final link = address(doc['url']);
    final keys = (doc['checked'] as List)
        .cast<String>()
        .where(_labels.containsKey)
        .toSet();
    rev = result['rev'] as int;
    url.text = initial && link.isEmpty ? eventPost(widget.event) ?? '' : link;
    text.text = doc['text'];
    checked
      ..clear()
      ..addAll(keys);
    conflict = dirty = false;
    selected.clear();
  }

  Future<void> prefs() async {
    final p = (await call('prefs'))['preferences'] as Json;
    if (!mounted) return;
    tone = commentTones.contains(p['tone']) ? p['tone'] : commentTones.first;
    interests.text = p['interests'] ?? '';
    emoji = p['emoji'] == true;
    friends = (p['friends'] as List).cast<String>().map((f) => '@$f').toList();
    selected.removeWhere((s) => s.startsWith('@'));
  }

  Future<void> load() async {
    if (dirty && !await confirm('현재 편집 내용을 버리고 저장본을 불러올까요?', '불러오기')) return;
    await run(() async {
      final result = await call('load');
      if (!mounted) return;
      apply(result, initial: true);
      drafts = [];
      await prefs();
      if (mounted) await analyze(initial: true);
    });
  }

  Future<void> analyze({bool initial = false}) async {
    final data = await call('analyze', {
      'source': source.text,
      'url': address(url.text),
    });
    if (!mounted) return;
    final link = address(data['url']);
    if (!initial && url.text != link) dirty = true;
    url.text = link;
    platform = data['platform'];
    kind = data['kind'];
    mentions = data['mentions'];
    hashtags = (data['hashtags'] as List).cast<String>().toSet().toList();
    selected.clear();
    tasks = {
      for (final t in (data['tasks'] as List).cast<Json>())
        if (_labels.containsKey(t['key']))
          t['key'] as String: t['label'] as String,
    };
    tasks.putIfAbsent('comment', () => _labels['comment']!);
    if (!initial) notice = '참여 항목을 갱신했습니다. 원문과 대조해 주세요.';
  }

  Future<void> save({bool clear = false}) async {
    if (conflict || rev == null) return;
    if (clear && !await confirm('웹과 앱의 저장된 댓글과 참여 항목을 모두 삭제할까요?', '삭제')) return;
    await run(() async {
      final doc = clear
          ? <String, dynamic>{'url': '', 'text': '', 'checked': []}
          : {
              'url': address(url.text),
              'text': text.text,
              'checked': checked.toList(),
            };
      final result = await call('save', {'rev': rev, 'document': doc});
      if (!mounted) return;
      apply(result);
      if (clear) drafts = [];
      notice = clear ? '저장된 댓글을 삭제했습니다.' : '댓글과 참여 항목을 저장했습니다.';
    });
  }

  Future<void> settings() async {
    FocusScope.of(context).unfocus();
    final expired = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            CommentSettings(cloud: widget.cloud, account: widget.account),
      ),
    );
    if (!mounted) return;
    if (expired == true) {
      Navigator.pop(context, CommentOutcome.expired);
      return;
    }
    await run(prefs);
  }

  Future<void> draft() async {
    if (!consent) return;
    await run(() async {
      final subject = topic.text.trim();
      if (subject.isEmpty) throw const CloudError('댓글 주제를 입력하세요.');
      if (_quiz.hasMatch(subject) && notes.text.trim().isEmpty) {
        throw const CloudError('퀴즈의 정답을 직접 확인해 입력하세요.');
      }
      if ([subject, notes.text, interests.text].any(unsafeCommentInput)) {
        throw const CloudError('개인정보, 계정, 링크와 해시태그를 제외하세요.');
      }
      // Build a strict allowlist. Never spread the event, source or preferences.
      final result = await call('draft', {
        'topic': subject,
        'notes': notes.text.trim(),
        'interests': interests.text.trim(),
        'tone': tone,
        'emoji': emoji,
        'consent': true,
      });
      final values = (result['drafts'] as List).cast<String>();
      if (values.length != 3 ||
          values.any(
            (s) =>
                s.trim().isEmpty ||
                s.runes.length > 1000 ||
                sensitive(s) ||
                s.contains('#'),
          )) {
        throw const CloudError('초안을 확인할 수 없습니다. 다시 시도해 주세요.');
      }
      drafts = values;
    });
  }

  void changed() {
    dirty = true;
    notice = null;
    consent = false;
  }

  void insert(String value) {
    if (value.runes.length > 1000) {
      setState(() => error = '내 댓글은 태그를 포함해 1,000자까지 입력할 수 있습니다.');
      return;
    }
    setState(() {
      text.text = value;
      changed();
      selected.clear();
      error = null;
    });
    final anchor = editorKey.currentContext;
    if (anchor != null) Scrollable.ensureVisible(anchor);
  }

  void appendTags() {
    final existing = RegExp(
      r'@[a-z0-9_]+(?:\.[a-z0-9_]+)*|#[\p{L}\p{N}_]+',
      unicode: true,
    ).allMatches(text.text.toLowerCase()).map((m) => m[0]).toSet();
    final extra = selected.where(
      (tag) => !existing.contains(tag.toLowerCase()),
    );
    insert(
      [
        if (text.text.trim().isNotEmpty) text.text.trimRight(),
        ...extra,
      ].join(' '),
    );
  }

  Future<void> copy() => run(() async {
    if (text.text.trim().isEmpty) throw const CloudError('복사할 댓글을 입력하세요.');
    await Clipboard.setData(ClipboardData(text: text.text));
    notice = '댓글을 복사했습니다. 게시물에 직접 붙여 넣으세요.';
  });

  Widget field(
    TextEditingController c,
    String label,
    int max, {
    int lines = 1,
    bool stored = false,
  }) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: TextField(
      controller: c,
      readOnly: busy,
      minLines: lines,
      maxLines: lines + 2,
      maxLength: max,
      keyboardType: c == url ? TextInputType.url : TextInputType.multiline,
      enableIMEPersonalizedLearning: false,
      autocorrect: false,
      decoration: InputDecoration(
        labelText: label,
        alignLabelWithHint: true,
        counterText: c == text ? null : '',
      ),
      onChanged: (_) => setState(() {
        if (stored) changed();
        consent = false;
        if (c == url || c == source) {
          platform = '';
          kind = '';
          hashtags = [];
          selected.clear();
          mentions = 0;
          tasks = {'comment': _labels['comment']!};
        }
      }),
    ),
  );

  Widget panel(List<Widget> children) => Card(
    margin: const EdgeInsets.only(bottom: 12),
    elevation: 0,
    color: Theme.of(context).colorScheme.surface,
    child: Padding(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: children,
      ),
    ),
  );

  Widget composer() {
    final host = postAddress(url.text);
    final instagram = host != null
        ? host.contains('instagram.com/')
        : platform == 'instagram';
    final tags = [...hashtags, if (instagram) ...friends];
    final count = RegExp(
      r'@[\w.]+',
    ).allMatches(text.text.toLowerCase()).map((m) => m[0]).toSet().length;
    final labels = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        panel([
          Text(
            widget.event['title'] ?? '',
            style: labels.titleMedium,
            maxLines: 3,
            overflow: TextOverflow.ellipsis,
          ),
          const SizedBox(height: 12),
          KeyedSubtree(
            key: editorKey,
            child: field(text, '내 댓글', 1000, lines: 3, stored: true),
          ),
          if (mentions > 0 && (!instagram || count < mentions))
            Text(
              instagram
                  ? '친구 $mentions명 태그가 필요해 보여요. 현재 $count명입니다.'
                  : '친구 태그 $mentions명은 게시물에서 직접 지정해 주세요.',
            ),
          if (tasks.containsKey('hashtag') && !text.text.contains('#'))
            const Text('필수 해시태그를 원문에서 확인하세요.'),
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              FilledButton(
                onPressed: conflict ? null : save,
                child: const Text('웹에 댓글 저장'),
              ),
              OutlinedButton(onPressed: copy, child: const Text('댓글 복사')),
            ],
          ),
          const SizedBox(height: 8),
          Text('댓글은 직접 게시하세요. 복사한 내용은 클립보드에 남습니다.', style: labels.bodySmall),
        ]),
        aiPanel(),
        if (tags.isNotEmpty || mentions > 0)
          panel([
            Text('태그 선택', style: labels.titleMedium),
            Text(
              instagram
                  ? '공지에서 필요한 태그만 선택하세요. 친구는 댓글 설정에 등록할 수 있어요.'
                  : '페이스북 친구는 게시물에서 직접 선택하세요.',
            ),
            Wrap(
              spacing: 6,
              children: [
                for (final tag in tags)
                  FilterChip(
                    label: Text(tag, overflow: TextOverflow.ellipsis),
                    selected: selected.contains(tag),
                    onSelected: (yes) => setState(() {
                      if (yes) {
                        selected.add(tag);
                      } else {
                        selected.remove(tag);
                      }
                    }),
                  ),
              ],
            ),
            if (tags.isNotEmpty)
              OutlinedButton(
                onPressed: selected.isEmpty ? null : appendTags,
                child: const Text('선택한 태그 추가'),
              ),
          ]),
      ],
    );
  }

  Widget aiPanel() => panel([
    ExpansionTile(
      tilePadding: EdgeInsets.zero,
      shape: const Border(),
      leading: const Icon(Icons.auto_awesome_outlined),
      title: const Text('AI 댓글 초안'),
      subtitle: Text(kind.isEmpty ? '한국어 초안 3개 만들기' : '$kind · 초안 3개'),
      children: [
        field(topic, '댓글 주제', 300),
        if (_quiz.hasMatch(topic.text))
          const Text('퀴즈는 확인한 답을 적어 주세요. 댓글 맨 앞에 그대로 붙습니다.'),
        field(notes, '내 의견 또는 퀴즈 답', 300, lines: 2),
        field(interests, '관심사', 150),
        Wrap(
          spacing: 6,
          children: [
            for (final name in commentTones)
              ChoiceChip(
                label: Text(name),
                selected: name == tone,
                onSelected: (_) => setState(() {
                  tone = name;
                  consent = false;
                }),
              ),
          ],
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('이모지 사용'),
          value: emoji,
          onChanged: (v) => setState(() {
            emoji = v;
            consent = false;
          }),
        ),
        const Text(
          '주제, 내 의견, 관심사와 말투 설정을 Vercel AI Gateway를 통해 NVIDIA에 보냅니다. 제공자가 보관할 수 있습니다. 개인정보, 링크, 친구 태그와 해시태그는 제외하세요.',
        ),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('이번 AI 전송에 동의합니다'),
          value: consent,
          onChanged: (v) => setState(() => consent = v == true),
        ),
        FilledButton.tonal(
          onPressed: consent ? draft : null,
          child: const Text('초안 3개 만들기'),
        ),
        if (drafts.isNotEmpty) const Text('선택하면 내 댓글을 바꿉니다. 내용을 확인한 뒤 적용하세요.'),
        for (final (i, value) in drafts.indexed) ...[
          const Divider(),
          Text(value),
          TextButton(
            onPressed: () => insert(value),
            child: Text('초안 ${i + 1} 적용'),
          ),
        ],
      ],
    ),
  ]);

  Widget checklist() {
    final rows = {
      ...tasks,
      for (final k in checked)
        if (!tasks.containsKey(k)) k: _labels[k]!,
    };
    final link = postAddress(url.text);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        panel([
          Text(
            '참여 확인  ${checked.length} / ${rows.length}',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          for (final entry in rows.entries)
            CheckboxListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(entry.value),
              value: checked.contains(entry.key),
              onChanged: (yes) => setState(() {
                changed();
                if (yes == true) {
                  checked.add(entry.key);
                } else {
                  checked.remove(entry.key);
                }
              }),
            ),
          if (rows.containsKey('proof') ||
              rows.containsKey('follow') ||
              isProofEvent(widget.event))
            OutlinedButton.icon(
              onPressed: busy
                  ? null
                  : () => ProofPage.show(context, {
                      ...widget.event,
                      if (link != null) 'entryUrl': link,
                    }, widget.open),
              icon: const Icon(Icons.screenshot_outlined),
              label: const Text('구독 인증 캡처'),
            ),
          const Text('실제로 마친 항목만 체크하고 댓글과 함께 저장하세요. 응모 완료는 이벤트 상세에서 직접 기록하세요.'),
          TextButton(
            onPressed: () => leave(CommentOutcome.mark),
            child: const Text('응모 상태 기록'),
          ),
        ]),
        panel([
          Text(
            '인스타그램 · 페이스북 원문',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 12),
          field(url, '게시물 주소', 2048, stored: true),
          OutlinedButton.icon(
            onPressed: link == null ? null : () => widget.open(context, link),
            icon: const Icon(Icons.open_in_new),
            label: const Text('게시물 열기'),
          ),
          const SizedBox(height: 12),
          field(source, '이벤트 공지', 4000, lines: 4),
          const Text('원문을 붙여 넣으면 참여 조건을 다시 분석할 수 있어요. 공지와 주소는 AI에 보내지 않습니다.'),
          FilledButton.tonal(
            onPressed: () => run(() => analyze()),
            child: const Text('참여 조건 분석'),
          ),
        ]),
        if (rev != 0)
          TextButton(
            onPressed: conflict ? null : () => save(clear: true),
            child: const Text('저장한 댓글 삭제'),
          ),
      ],
    );
  }

  Widget scroll(Widget child) =>
      SingleChildScrollView(padding: const EdgeInsets.all(12), child: child);

  @override
  Widget build(BuildContext context) => PopScope<CommentOutcome>(
    canPop: !busy && !dirty,
    onPopInvokedWithResult: (didPop, _) {
      if (!didPop) leave();
    },
    child: Scaffold(
      appBar: AppBar(
        title: const Text('댓글 응모'),
        actions: [
          IconButton(
            tooltip: '댓글 설정',
            onPressed: busy ? null : settings,
            icon: const Icon(Icons.tune),
          ),
          IconButton(
            tooltip: '댓글 새로고침',
            onPressed: busy ? null : load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (busy) const LinearProgressIndicator(),
            if (error != null || notice != null)
              Semantics(
                liveRegion: true,
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 6,
                  ),
                  child: Text(
                    error ?? notice!,
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: error != null
                          ? Theme.of(context).colorScheme.error
                          : Theme.of(context).colorScheme.primary,
                    ),
                  ),
                ),
              ),
            if (!busy && (rev == null || conflict))
              OutlinedButton(onPressed: load, child: const Text('최신 정보 불러오기')),
            if (rev != null)
              Expanded(
                child: AbsorbPointer(
                  absorbing: busy,
                  child: LayoutBuilder(
                    builder: (context, c) => c.maxWidth >= 760
                        ? Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(child: scroll(composer())),
                              Expanded(child: scroll(checklist())),
                            ],
                          )
                        : scroll(Column(children: [composer(), checklist()])),
                  ),
                ),
              ),
          ],
        ),
      ),
    ),
  );
}
