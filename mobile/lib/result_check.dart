import 'package:flutter/material.dart';

import 'cloud.dart';

/// Days after the deadline when no announcement date is known.
const resultGrace = 14;

String _shift(String day, int days) => DateTime.parse(
  '${day}T00:00:00Z',
).add(Duration(days: days)).toIso8601String().substring(0, 10);

/// Entered events whose result should be out by [today]. Oldest first.
List<Json> dueResults(List<Json> events, String today) {
  final cutoff = _shift(today, -resultGrace);
  String at(Json e) => (e['announcement'] ?? '').toString().isNotEmpty
      ? e['announcement'].toString()
      : (e['end'] ?? '').toString();
  return events.where((e) {
    if (e['state'] != 'entered') return false;
    final announced = (e['announcement'] ?? '').toString();
    final end = (e['end'] ?? '').toString();
    return announced.isNotEmpty
        ? announced.compareTo(today) <= 0
        : end.isNotEmpty && end.compareTo(cutoff) <= 0;
  }).toList()..sort((a, b) => at(a).compareTo(at(b)));
}

/// Announcement notice, source and a search page. Search runs only on tap.
List<(String, String)> resultLinks(Json e) {
  final out = <(String, String)>[];
  final result = RegExp(
    r'''https://[^\s<>"']+''',
  ).firstMatch((e['result'] ?? '').toString())?[0];
  if (result != null) out.add(('발표 안내', result));
  final url = (e['url'] ?? '').toString();
  if (url.startsWith('http')) out.add(('원문 공지', url));
  final direct = (e['directUrl'] ?? '').toString();
  if (direct.startsWith('http') && direct != url) out.add(('응모 페이지', direct));
  final query = [
    e['host'],
    e['title'],
    '당첨자 발표',
  ].where((x) => x != null).join(' ');
  out.add((
    '당첨자 발표 검색',
    'https://search.naver.com/search.naver?query=${Uri.encodeQueryComponent(query)}',
  ));
  return out;
}

class ResultCheckPage extends StatefulWidget {
  final List<Json> events;
  final String today;
  final Future<void> Function(BuildContext context, String address) open;

  /// Records [state] for [ids] and returns the refreshed events.
  final Future<List<Json>> Function(List<String> ids, String state) onMark;
  const ResultCheckPage({
    super.key,
    required this.events,
    required this.today,
    required this.open,
    required this.onMark,
  });
  @override
  State<ResultCheckPage> createState() => _ResultCheckPageState();
}

class _ResultCheckPageState extends State<ResultCheckPage> {
  late List<Json> due = dueResults(widget.events, widget.today);
  final picked = <String>{};
  bool busy = false;

  Future<void> mark(List<String> ids, String state) async {
    if (ids.isEmpty || busy) return;
    final label = state == 'won' ? '당첨' : '미당첨';
    if (ids.length > 1) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          content: Text('${ids.length}건을 $label으로 기록할까요?'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('취소'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('기록'),
            ),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    setState(() => busy = true);
    final messenger = ScaffoldMessenger.of(context);
    try {
      final events = await widget.onMark(ids, state);
      if (!mounted) return;
      setState(() {
        due = dueResults(events, widget.today);
        picked.clear();
      });
      messenger.showSnackBar(
        SnackBar(content: Text('${ids.length}건을 $label으로 기록했어요.')),
      );
    } on CloudError catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      messenger.showSnackBar(
        const SnackBar(content: Text('기록하지 못했어요. 잠시 후 다시 시도하세요.')),
      );
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget tile(Json e) {
    final id = e['id'].toString();
    final announced = (e['announcement'] ?? '').toString();
    final when = announced.isNotEmpty
        ? '발표 $announced'
        : '마감 ${e['end']} · 발표일 미정';
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(4, 4, 12, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            CheckboxListTile(
              value: picked.contains(id),
              controlAffinity: ListTileControlAffinity.leading,
              contentPadding: EdgeInsets.zero,
              title: Text(e['title'].toString()),
              subtitle: Text('${e['host'] ?? ''} · $when'),
              onChanged: busy
                  ? null
                  : (on) => setState(
                      () => on == true ? picked.add(id) : picked.remove(id),
                    ),
            ),
            Padding(
              padding: const EdgeInsets.only(left: 12),
              child: Wrap(
                spacing: 6,
                runSpacing: 4,
                children: [
                  for (final (label, url) in resultLinks(e))
                    ActionChip(
                      avatar: const Icon(Icons.open_in_new, size: 16),
                      label: Text(label),
                      onPressed: () => widget.open(context, url),
                    ),
                  OutlinedButton(
                    onPressed: busy ? null : () => mark([id], 'won'),
                    child: const Text('당첨'),
                  ),
                  OutlinedButton(
                    onPressed: busy ? null : () => mark([id], 'lost'),
                    child: const Text('미당첨'),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final all = due.isNotEmpty && picked.length == due.length;
    return Scaffold(
      appBar: AppBar(title: const Text('당첨 확인')),
      body: due.isEmpty
          ? const Center(child: Text('확인할 발표가 없어요.'))
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
              children: [
                const Text(
                  '발표일이 지났거나, 발표일이 없고 마감 후 $resultGrace일이 지난 응모예요. 발표를 확인한 뒤 기록하세요.',
                ),
                CheckboxListTile(
                  value: all,
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text('전체 선택 (${due.length}건)'),
                  onChanged: busy
                      ? null
                      : (on) => setState(() {
                          picked.clear();
                          if (on == true)
                            picked.addAll(due.map((e) => e['id'].toString()));
                        }),
                ),
                for (final e in due) tile(e),
              ],
            ),
      bottomNavigationBar: due.isEmpty
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: busy || picked.isEmpty
                            ? null
                            : () => mark(picked.toList(), 'won'),
                        child: Text('선택 당첨 (${picked.length})'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton(
                        onPressed: busy || picked.isEmpty
                            ? null
                            : () => mark(picked.toList(), 'lost'),
                        child: Text('선택 미당첨 (${picked.length})'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
    );
  }
}
