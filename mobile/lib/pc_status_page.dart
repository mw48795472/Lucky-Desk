import 'package:flutter/material.dart';
import 'cloud.dart';
import 'pc_agent.dart';
import 'pc_monitor.dart';

/// The server scopes personal jobs to the signed-in account. Do not display
/// raw worker identifiers, pairing secrets, requests or arbitrary URLs.
class PcStatusPage extends StatefulWidget {
  const PcStatusPage({
    super.key,
    required this.account,
    required this.cloud,
    required this.onSnapshot,
    required this.analysis,
  });
  final Snapshot account;
  final Cloud cloud;
  final SnapshotUpdate onSnapshot;
  final Widget Function(Snapshot, Json, SnapshotUpdate) analysis;

  @override
  State<PcStatusPage> createState() => _PcStatusPageState();
}

class _PcStatusPageState extends PcMonitor<PcStatusPage> {
  @override
  late Snapshot current = widget.account;
  @override
  Cloud get cloud => widget.cloud;
  @override
  bool get waiting =>
      current.pcJobs.any((j) => pcPending(j['state'])) ||
      current.pcAgent?['running'] == true ||
      current.pcAgent?['request'] == true;
  @override
  void expired() {
    if (mounted && ModalRoute.of(context)?.isCurrent == true)
      Navigator.pop(context, true);
  }

  @override
  bool receive(Snapshot previous, Snapshot next) {
    if (!mounted || current != previous || !widget.onSnapshot(previous, next))
      return false;
    setState(() => current = next);
    return true;
  }

  Future<void> inspect(Json event) async {
    timer?.cancel();
    final page = widget.analysis(current, event, receive);
    final logout = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => page),
    );
    if (!mounted) return;
    if (logout == true) return expired();
    await refresh();
  }

  @override
  Widget build(BuildContext context) {
    final byId = {for (final item in current.events) item['id']: item};
    final jobs = current.pcJobs.toList();
    final recent = {for (final job in jobs) job['id']};
    final available = current.events.where(
      (item) => !recent.contains(item['id']) && canQueuePersonal(item),
    );
    return Scaffold(
      appBar: AppBar(title: const Text('PC 연결')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              pcConnection(current),
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            Text(
              current.pcConnected
                  ? '연동된 PC에서 작업 프로그램을 실행해야 링크를 찾을 수 있습니다.'
                  : '마지막 접속을 확인할 수 없는 경우 PC에서 연동 설정과 작업 프로그램을 확인하세요.',
            ),
            if (ownerProgress(current) case final progress?) Text(progress),
            controls(),
            if (jobs.isNotEmpty) ...[
              const Divider(),
              Text('최근 링크 탐색', style: Theme.of(context).textTheme.titleMedium),
              for (final job in jobs)
                ListTile(
                  title: Text(
                    byId[job['id']]?['title'] ?? '목록에 없는 이벤트',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        [
                          pcStates[job['state']] ?? '상태 미확인',
                          pcTime(job['checked']),
                        ].whereType<String>().join(' · '),
                      ),
                      if (pcJobDetail(job) case final detail?) Text(detail),
                    ],
                  ),
                  onTap: checking || !byId.containsKey(job['id'])
                      ? null
                      : () => inspect(byId[job['id']]!),
                ),
            ] else
              const Text('이 계정에서 요청한 PC 링크 탐색 기록이 없습니다.'),
            if (current.pcConnected && available.isNotEmpty) ...[
              const Divider(),
              Text(
                '링크 탐색 요청 가능',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              for (final item in available.take(10))
                ListTile(
                  title: Text(
                    item['title'] ?? '',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(item['source']),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: checking ? null : () => inspect(item),
                ),
            ],
            const SizedBox(height: 8),
            const Text('이벤트 상세의 AI 에이전트 분석에서도 링크와 탐색 결과를 확인할 수 있습니다.'),
          ],
        ),
      ),
    );
  }
}
