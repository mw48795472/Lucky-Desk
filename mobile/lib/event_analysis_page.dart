import 'package:flutter/material.dart';

import 'cloud.dart';
import 'entry_links.dart';
import 'event_analysis.dart';
import 'comment_links.dart';
import 'comment_page.dart';
import 'pc_monitor.dart';
import 'proof_page.dart';
import 'survey.dart';
import 'survey_page.dart';
import 'pc_agent.dart';
import 'proof_links.dart';

class EventAnalysisPage extends StatefulWidget {
  final Json event;
  final Snapshot account;
  final Cloud cloud;
  final SnapshotUpdate? onSnapshot;
  final Future<void> Function(BuildContext, String) open;

  const EventAnalysisPage({
    super.key,
    required this.event,
    required this.account,
    required this.cloud,
    required this.open,
    this.onSnapshot,
  });

  @override
  State<EventAnalysisPage> createState() => _EventAnalysisPageState();
}

class _EventAnalysisPageState extends State<EventAnalysisPage> {
  late final source = TextEditingController(
    text: noticeForAnalysis(widget.event),
  );
  late Snapshot account = widget.account;
  late Json event = widget.event;
  late List<EntryLink> links = eventEntryLinks(event);

  bool receive(Snapshot previous, Snapshot next) {
    if (!mounted || previous != account || previous.key != next.key)
      return false;
    final updated = next.eventById(event['id']);
    if (updated == null || widget.onSnapshot?.call(previous, next) == false)
      return false;
    setState(() {
      account = next;
      event = updated;
      links = eventEntryLinks(updated);
    });
    return true;
  }

  final scroll = ScrollController();
  List<ParticipationStep>? steps;
  String? error;
  bool consent = false, busy = false;

  @override
  void dispose() {
    source.dispose();
    scroll.dispose();
    super.dispose();
  }

  void expired() {
    if (mounted && ModalRoute.of(context)?.isCurrent == true) {
      Navigator.pop(context, true);
    }
  }

  String? get problem {
    final text = source.text.trim();
    if (text.isEmpty) return '공지에서 참여 방법을 복사해 입력하세요.';
    if (text.runes.length > maxNoticeLength) return '공지를 1,600자 이내로 줄여 주세요.';
    if (privateNotice(text)) return '개인정보, 링크, 계정과 인증 정보를 빼고 입력하세요.';
    return null;
  }

  Future<void> analyze() async {
    if (busy || !consent || problem != null) return;
    FocusScope.of(context).unfocus();
    final approved = source.text.trim();
    setState(() {
      busy = true;
      consent = false;
      error = null;
    });
    try {
      final response = await widget.cloud.survey(
        account,
        event['id'],
        'analyzeEvent',
        {'source': approved, 'consent': true},
      );
      if (!mounted) return;
      steps = parseEventAnalysis(response, approved);
      scroll.jumpTo(0);
    } on CloudError catch (e) {
      if (e.status == 401) return expired();
      error = e.message;
    } catch (_) {
      error = '분석하지 못했습니다. 연결 상태를 확인한 뒤 다시 시도하세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget review() {
    final invalid = problem;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('참여 방법 확인', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 8),
        const Text(
          '아래 공지에서 참여 조건과 근거를 찾습니다. 웹을 검색하지 않으며 분석 결과를 계정에 저장하거나 응모하지 않습니다.',
        ),
        const SizedBox(height: 16),
        TextField(
          controller: source,
          minLines: 4,
          maxLines: 8,
          maxLength: maxNoticeLength,
          enabled: !busy,
          decoration: InputDecoration(
            labelText: '분석할 공지',
            alignLabelWithHint: true,
            helperText: '제목과 참여 안내에서 일부 링크와 민감한 줄을 제외했습니다. 원문과 대조해 내용을 수정하세요.',
            helperMaxLines: 4,
            errorText: invalid,
            errorMaxLines: 3,
          ),
          onChanged: (_) => setState(() {
            consent = false;
            error = null;
          }),
        ),
        const SizedBox(height: 12),
        const Text(
          '검토한 공지를 Vercel AI Gateway를 통해 NVIDIA에 전송합니다. 제공자가 내용을 보관할 수 있으니 개인정보를 지워 주세요.',
        ),
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: const Text('이번 AI 전송에 동의합니다'),
          value: consent,
          onChanged: busy || invalid != null
              ? null
              : (value) => setState(() => consent = value == true),
        ),
        if (error != null)
          Semantics(
            liveRegion: true,
            child: Text(
              error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
        if (busy) ...[
          const LinearProgressIndicator(),
          const SizedBox(height: 8),
          const Text('AI가 공지를 분석하고 있습니다.'),
        ] else
          FilledButton.icon(
            onPressed: consent && invalid == null ? analyze : null,
            icon: const Icon(Icons.auto_awesome),
            label: const Text('참여 조건 분석'),
          ),
      ],
    );
  }

  Widget results(List<ParticipationStep> items) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Text('AI 분석 결과', style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 8),
      Text(
        items.isEmpty
            ? '공지에서 참여 조건을 찾지 못했습니다. 참여 방법이 적힌 부분을 추가해 다시 분석하세요.'
            : 'AI가 잘못 해석할 수 있어요. 아래 근거를 실제 공지와 대조해 주세요.',
      ),
      for (final item in items)
        Card(
          margin: const EdgeInsets.only(top: 12),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  switch (item.priority) {
                    'required' => '필수',
                    'optional' => '선택',
                    _ => '확인 필요',
                  },
                  style: TextStyle(
                    color: Theme.of(context).colorScheme.primary,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                Text(
                  item.label,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 6),
                SelectableText(item.evidence),
              ],
            ),
          ),
        ),
      const SizedBox(height: 12),
      OutlinedButton.icon(
        onPressed: () {
          setState(() => steps = null);
          scroll.jumpTo(0);
        },
        icon: const Icon(Icons.edit_outlined),
        label: const Text('공지 수정 후 다시 분석'),
      ),
    ],
  );

  Future<void> survey() async {
    final item = event, base = account;
    final end = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => SurveyPage(
          event: item,
          open: widget.open,
          importSingleLink: true,
          request: (action, body) =>
              widget.cloud.survey(base, item['id'], action, body),
        ),
      ),
    );
    if (end == true) expired();
  }

  Future<void> comment() async {
    final item = event, base = account;
    final end = await Navigator.push<CommentOutcome>(
      context,
      MaterialPageRoute(
        builder: (_) => CommentPage(
          event: item,
          cloud: widget.cloud,
          account: base,
          open: widget.open,
        ),
      ),
    );
    if (!mounted) return;
    if (end == CommentOutcome.expired) expired();
    if (end == CommentOutcome.mark) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('응모를 마치셨다면 이벤트 상세에서 기록을 저장하세요.')),
      );
    }
  }

  Widget linkTile(EntryLink link, {String? evidence}) => Card(
    child: ListTile(
      title: Text(link.label),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(Uri.parse(link.address).host),
          if (evidence != null) Text(evidence),
        ],
      ),
      trailing: const Icon(Icons.open_in_new),
      onTap: busy ? null : () => widget.open(context, link.address),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final direct = eventDirectLink(event);
    final other = links.where((item) => item.address != direct);
    final job = event['directKind'] == 'pc'
        ? account.jobFor(event['id'])
        : null;
    // A failed retry may leave the previous verified shortcut in place.
    final evidence =
        job?['state'] == 'verified' &&
            (job?['url'] == null || job?['url'] == event['directUrl'])
        ? pcJobDetail(job)
        : null;
    return Scaffold(
      appBar: AppBar(title: const Text('AI 에이전트 분석')),
      body: SafeArea(
        child: SingleChildScrollView(
          controller: scroll,
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 32),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (direct != null) linkTile(links.first, evidence: evidence),
              if (steps case final items?) results(items) else review(),
              if (account.hasPcAgent || account.pcLinks != null)
                PcAgentPanel(
                  key: ValueKey((account.key, event['id'])),
                  event: event,
                  account: account,
                  cloud: widget.cloud,
                  onExpired: expired,
                  onSnapshot: receive,
                ),
              if (other.isNotEmpty) ...[
                const Divider(height: 32),
                Text(
                  '이벤트 관련 링크',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                for (final link in other) linkTile(link),
              ],
              if (formLinks(event).isNotEmpty)
                OutlinedButton.icon(
                  onPressed: busy ? null : survey,
                  icon: const Icon(Icons.edit_note),
                  label: const Text('설문 답변 · AI 초안'),
                ),
              if (isCommentEvent(event))
                OutlinedButton.icon(
                  onPressed: busy ? null : comment,
                  icon: const Icon(Icons.chat_bubble_outline),
                  label: const Text('댓글 응모 · AI 초안'),
                ),
              if (isProofEvent(event))
                OutlinedButton.icon(
                  onPressed: busy
                      ? null
                      : () => ProofPage.show(context, event, widget.open),
                  icon: const Icon(Icons.screenshot_outlined),
                  label: const Text('구독 인증 캡처'),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
