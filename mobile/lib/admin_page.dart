import 'package:flutter/material.dart';

import 'cloud.dart';
import 'design.dart';
import 'insights.dart' show comma;

/// The owner's admin screen: members and the event collector.
///
/// The server decides who is an admin (`admin: true` in the account data) and
/// checks it again on every `admin` request. Members' names, phone numbers,
/// comments and survey answers are never part of this screen.
class AdminPage extends StatefulWidget {
  const AdminPage({
    super.key,
    required this.account,
    required this.cloud,
    this.now,
  });
  final Snapshot account;
  final Cloud cloud;

  /// The clock, replaceable in tests.
  final DateTime Function()? now;

  @override
  State<AdminPage> createState() => _AdminPageState();
}

class _AdminPageState extends State<AdminPage> {
  Json? overview;
  String error = '';
  bool busy = true;
  int tab = 0;
  String query = '';
  bool suspendedOnly = false;

  DateTime get now => (widget.now ?? DateTime.now)();

  @override
  void initState() {
    super.initState();
    request('overview');
  }

  /// Every action answers with a fresh overview.
  Future<bool> request(String action, [Json fields = const {}]) async {
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final next = await widget.cloud.admin(widget.account, action, fields);
      if (!mounted) return false;
      setState(() {
        overview = next;
        busy = false;
      });
      return true;
    } on CloudError catch (e) {
      if (!mounted) return false;
      if (e.status == 401) {
        Navigator.pop(context, true);
        return false;
      }
      setState(() {
        busy = false;
        error = e.status == 403
            ? '관리자 권한이 없는 계정이에요.'
            : e.status == 404
            ? '서버에 관리자 기능이 아직 없어요. 웹을 업데이트한 뒤 다시 열어 주세요.'
            : e.message;
      });
      return false;
    } catch (_) {
      if (!mounted) return false;
      setState(() {
        busy = false;
        error = '관리자 정보를 불러오지 못했어요. 잠시 후 다시 시도하세요.';
      });
      return false;
    }
  }

  List<Json> get members {
    final list = overview?['members'];
    return list is List ? list.whereType<Json>().toList() : const [];
  }

  Json get collector {
    final value = overview?['collector'];
    return value is Map ? Json.from(value) : const {};
  }

  DateTime? time(Object? value) =>
      value is String ? DateTime.tryParse(value)?.toLocal() : null;

  /// "방금", "5분 전", "3시간 전", "2일 전", or a date.
  String ago(Object? value, [String none = '기록 없음']) {
    final at = time(value);
    if (at == null) return none;
    final gap = now.difference(at);
    if (gap.inMinutes < 1) return '방금';
    if (gap.inHours < 1) return '${gap.inMinutes}분 전';
    if (gap.inDays < 1) return '${gap.inHours}시간 전';
    if (gap.inDays < 30) return '${gap.inDays}일 전';
    return '${at.year}. ${at.month}. ${at.day}.';
  }

  String day(Object? value) {
    final at = time(value);
    return at == null ? '-' : '${at.year}. ${at.month}. ${at.day}.';
  }

  static String nameOf(Json m) {
    final id = (m['account'] ?? '').toString();
    return RegExp(r'^em[a-f0-9]{30}$').hasMatch(id)
        ? '이메일 회원 ${id.substring(id.length - 4)}'
        : id;
  }

  bool recent(Json m) {
    final at = time(m['lastSeen']);
    return at != null && now.difference(at).inDays < 7;
  }

  int number(Object? value) => value is num ? value.toInt() : 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('관리자'),
        actions: [
          IconButton(
            tooltip: '새로고침',
            onPressed: busy ? null : () => request('overview'),
            icon: const Icon(Icons.refresh),
          ),
        ],
        bottom: busy
            ? const PreferredSize(
                preferredSize: Size.fromHeight(2),
                child: LinearProgressIndicator(minHeight: 2),
              )
            : null,
      ),
      body: SafeArea(
        child: ListView(
          key: PageStorageKey<int>(tab),
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          children: [
            SegmentedButton<int>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(
                  value: 0,
                  icon: Icon(Icons.group_outlined),
                  label: Text('회원'),
                ),
                ButtonSegment(
                  value: 1,
                  icon: Icon(Icons.travel_explore),
                  label: Text('수집기·서버'),
                ),
              ],
              selected: {tab},
              onSelectionChanged: (s) => setState(() => tab = s.first),
            ),
            const SizedBox(height: 12),
            if (error.isNotEmpty)
              Container(
                padding: const EdgeInsets.all(14),
                margin: const EdgeInsets.only(bottom: 12),
                decoration: BoxDecoration(
                  color: const Color(0xfffdecea),
                  borderRadius: BorderRadius.circular(16),
                ),
                child: Text(error, style: const TextStyle(color: alarm)),
              ),
            if (overview != null)
              ...(tab == 0 ? memberView() : collectorView()),
          ],
        ),
      ),
    );
  }

  List<Widget> memberView() {
    final all = members;
    final suspended = all.where((m) => m['suspended'] == true).length;
    final words = query.trim().toLowerCase();
    final shown = [
      for (final m in all)
        if ((!suspendedOnly || m['suspended'] == true) &&
            (words.isEmpty ||
                nameOf(m).toLowerCase().contains(words) ||
                '${m['account']}'.toLowerCase().contains(words)))
          m,
    ];
    return [
      StatTiles(
        tiles: [
          StatTile(
            Icons.group_outlined,
            mint,
            pine,
            '전체 회원',
            all.length,
            unit: '명',
            selected: !suspendedOnly,
            onTap: () => setState(() => suspendedOnly = false),
          ),
          StatTile(
            Icons.schedule,
            const Color(0xffe3ebff),
            const Color(0xff3456b8),
            '7일 내 접속',
            all.where(recent).length,
            unit: '명',
          ),
          StatTile(
            Icons.block,
            const Color(0xfffdecea),
            alarm,
            '정지',
            suspended,
            unit: '명',
            selected: suspendedOnly,
            onTap: () => setState(() => suspendedOnly = !suspendedOnly),
          ),
        ],
      ),
      const SizedBox(height: 12),
      TextField(
        key: const Key('admin-search'),
        decoration: const InputDecoration(
          prefixIcon: Icon(Icons.search),
          hintText: '아이디 검색',
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderSide: BorderSide.none,
            borderRadius: BorderRadius.all(Radius.circular(16)),
          ),
        ),
        onChanged: (v) => setState(() => query = v),
      ),
      const SizedBox(height: 12),
      if (shown.isEmpty)
        Padding(
          padding: const EdgeInsets.all(24),
          child: Text(
            all.isEmpty ? '아직 가입한 회원이 없어요.' : '조건에 맞는 회원이 없어요.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: muted),
          ),
        ),
      for (final m in shown) memberCard(m),
    ];
  }

  Widget memberCard(Json m) {
    final owner = m['owner'] == true;
    final stopped = m['suspended'] == true;
    return Card(
      elevation: 0,
      color: Colors.white,
      margin: const EdgeInsets.only(bottom: 10),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: busy ? null : () => manage(m),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      nameOf(m),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: ink,
                      ),
                    ),
                  ),
                  if (owner) const Tag('소유자', color: pine, background: mint),
                  if (stopped)
                    const Tag(
                      '정지',
                      color: alarm,
                      background: Color(0xfffdecea),
                    ),
                  const Icon(Icons.chevron_right, color: muted),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '가입 ${day(m['joined'])} · 최근 접속 ${ago(m['lastSeen'])}',
                style: const TextStyle(color: muted),
              ),
              const SizedBox(height: 2),
              Text(
                '저장 ${comma(number(m['events']))} · 응모 ${comma(number(m['entered']))} · 당첨 ${comma(number(m['won']))}',
                style: const TextStyle(color: muted),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> manage(Json m) async {
    final owner = m['owner'] == true;
    final stopped = m['suspended'] == true;
    final action = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(nameOf(m), style: Theme.of(sheet).textTheme.titleLarge),
              const SizedBox(height: 4),
              Text(
                '가입 ${day(m['joined'])} · 최근 접속 ${ago(m['lastSeen'])}',
                style: const TextStyle(color: muted),
              ),
              const SizedBox(height: 16),
              if (owner)
                const Text(
                  '소유자 계정은 정지하거나 삭제할 수 없어요.',
                  style: TextStyle(color: muted),
                )
              else ...[
                FilledButton.tonalIcon(
                  icon: Icon(stopped ? Icons.lock_open : Icons.block),
                  onPressed: () =>
                      Navigator.pop(sheet, stopped ? 'resume' : 'suspend'),
                  label: Text(stopped ? '정지 해제' : '이용 정지'),
                ),
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(foregroundColor: alarm),
                  icon: const Icon(Icons.delete_outline),
                  onPressed: () => Navigator.pop(sheet, 'delete'),
                  label: const Text('계정 삭제'),
                ),
                const SizedBox(height: 8),
                const Text(
                  '정지하면 다음 요청부터 로그인이 풀리고 다시 로그인할 수 없어요. 저장한 기록은 그대로 남아요.',
                  style: TextStyle(color: muted, fontSize: 13),
                ),
              ],
            ],
          ),
        ),
      ),
    );
    if (!mounted || action == null) return;
    final id = '${m['account']}';
    if (action == 'delete' && !await confirmDelete(m)) return;
    if (action == 'suspend' && !await confirmSuspend(m)) return;
    final done = await request(action, {
      'account': id,
      if (action == 'delete') 'confirm': id,
    });
    if (!done || !mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(switch (action) {
          'suspend' => '${nameOf(m)} 계정을 정지했어요.',
          'resume' => '${nameOf(m)} 계정의 정지를 풀었어요.',
          _ => '${nameOf(m)} 계정을 삭제했어요.',
        }),
      ),
    );
  }

  Future<bool> confirmSuspend(Json m) async =>
      await showDialog<bool>(
        context: context,
        builder: (dialog) => AlertDialog(
          title: const Text('이용 정지'),
          content: Text('${nameOf(m)} 계정을 정지할까요? 언제든 다시 풀 수 있어요.'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialog, false),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialog, true),
              child: const Text('정지'),
            ),
          ],
        ),
      ) ==
      true;

  /// Deleting cannot be undone, so the admin types the account id.
  Future<bool> confirmDelete(Json m) async =>
      await showDialog<bool>(
        context: context,
        builder: (_) => _DeleteDialog(id: '${m['account']}', name: nameOf(m)),
      ) ==
      true;

  List<Widget> collectorView() {
    final c = collector;
    final last = time(c['lastSuccess']);
    final stalled = last == null || now.difference(last).inHours >= 6;
    final sources = c['sources'] is List
        ? (c['sources'] as List).whereType<Json>().toList()
        : <Json>[];
    final failures = c['failures'] is List
        ? (c['failures'] as List).whereType<Json>().toList()
        : <Json>[];
    final ai = c['ai'] is Map
        ? Json.from(c['ai'] as Map)
        : const <String, dynamic>{};
    final most = failures.fold<int>(1, (top, f) {
      final n = number(f['count']);
      return n > top ? n : top;
    });
    return [
      section(
        stalled ? Icons.warning_amber_rounded : Icons.check_circle_outline,
        stalled ? '수집이 멈춘 것 같아요' : '수집기 정상',
        color: stalled ? alarm : pine,
        children: [
          if (stalled)
            const Padding(
              padding: EdgeInsets.only(bottom: 8),
              child: Text(
                '6시간 넘게 성공한 수집이 없어요. Cloudflare 예약 작업과 실패 이유를 확인하세요.',
                style: TextStyle(color: alarm),
              ),
            ),
          row('마지막 실행', ago(c['lastRun'])),
          row('마지막 성공', ago(c['lastSuccess'])),
          row('최근 24시간 추가', '${comma(number(c['added24h']))}건'),
          row('전체 이벤트', '${comma(number(c['events']))}건'),
        ],
      ),
      if (sources.isNotEmpty)
        section(
          Icons.public,
          '수집처별 상태',
          children: [
            for (final s in sources)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${s['source'] ?? '-'}',
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              color: ink,
                            ),
                          ),
                          Text(
                            [
                              ago(s['checked']),
                              '${comma(number(s['added']))}건 추가',
                              if ('${s['reason'] ?? ''}'.isNotEmpty)
                                '${s['reason']}',
                            ].join(' · '),
                            style: const TextStyle(color: muted, fontSize: 13),
                          ),
                        ],
                      ),
                    ),
                    switch (s['state']) {
                      'ok' => const Tag('정상', color: pine, background: mint),
                      'skipped' => const Tag('건너뜀'),
                      _ => const Tag(
                        '실패',
                        color: alarm,
                        background: Color(0xfffdecea),
                      ),
                    },
                  ],
                ),
              ),
          ],
        ),
      if (failures.isNotEmpty)
        section(
          Icons.report_gmailerrorred,
          '최근 24시간 실패 이유',
          children: [
            for (final f in failures)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    row(
                      '${f['label'] ?? f['reason'] ?? '기타'}',
                      '${comma(number(f['count']))}건',
                    ),
                    ClipRRect(
                      borderRadius: BorderRadius.circular(4),
                      child: LinearProgressIndicator(
                        value: number(f['count']) / most,
                        minHeight: 6,
                        color: alarm,
                        backgroundColor: const Color(0xfffdecea),
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      if (ai.isNotEmpty)
        section(
          Icons.auto_awesome,
          'AI 사용량',
          children: [
            if (ai['provider'] != null) row('사용 중', '${ai['provider']}'),
            row(
              '최근 24시간 요청',
              ai['limit'] is num
                  ? '${comma(number(ai['requests24h']))} / ${comma(number(ai['limit']))}회'
                  : '${comma(number(ai['requests24h']))}회',
            ),
            if (ai['errors24h'] is num)
              row('실패', '${comma(number(ai['errors24h']))}회'),
          ],
        ),
    ];
  }

  Widget section(
    IconData icon,
    String title, {
    Color color = ink,
    required List<Widget> children,
  }) => Container(
    width: double.infinity,
    margin: const EdgeInsets.only(bottom: 12),
    padding: const EdgeInsets.all(16),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(20),
    ),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(icon, color: color),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                title,
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w800,
                  color: color,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        ...children,
      ],
    ),
  );

  Widget row(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 3),
    child: Row(
      children: [
        Expanded(
          child: Text(label, style: const TextStyle(color: muted)),
        ),
        Text(
          value,
          style: const TextStyle(fontWeight: FontWeight.w700, color: ink),
        ),
      ],
    ),
  );
}

class _DeleteDialog extends StatefulWidget {
  const _DeleteDialog({required this.id, required this.name});
  final String id, name;

  @override
  State<_DeleteDialog> createState() => _DeleteDialogState();
}

class _DeleteDialogState extends State<_DeleteDialog> {
  final typed = TextEditingController();

  @override
  void dispose() {
    typed.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('계정 삭제'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('${widget.name} 계정과 저장한 이벤트·댓글·설문·내 정보가 모두 지워지고 되돌릴 수 없어요.'),
        const SizedBox(height: 12),
        SelectableText(
          '확인하려면 아이디 ${widget.id} 를 입력하세요.',
          style: const TextStyle(color: muted),
        ),
        TextField(
          key: const Key('admin-delete-confirm'),
          controller: typed,
          autocorrect: false,
          onChanged: (_) => setState(() {}),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context, false),
        child: const Text('취소'),
      ),
      FilledButton(
        style: FilledButton.styleFrom(backgroundColor: alarm),
        onPressed: typed.text.trim() == widget.id
            ? () => Navigator.pop(context, true)
            : null,
        child: const Text('삭제'),
      ),
    ],
  );
}
