import 'package:flutter/material.dart';
import 'cloud.dart';
import 'pc_monitor.dart';

bool canQueuePc(Json event) {
  final end = event['end'];
  return event['id'] is String &&
      (event['id'] as String).trim().isNotEmpty &&
      event['state'] == 'open' &&
      event['closed'] != true &&
      event['directKind'] != 'saved' &&
      end is String &&
      RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(end) &&
      DateTime.tryParse(end)?.toIso8601String().substring(0, 10) == end;
}

bool personalSource(Json event) =>
    const {'프리티켓', '이벤트하우스'}.contains(event['source']);

bool canQueuePersonal(Json event) {
  if (!personalSource(event) || !canQueuePc(event)) return false;
  final now = DateTime.now().toUtc();
  final koreaDay = now
      .add(const Duration(hours: 9))
      .toIso8601String()
      .substring(0, 10);
  if ((event['end'] as String).compareTo(koreaDay) < 0) return false;
  final until = event['until'];
  return until == null ||
      until == '' ||
      (until is String && DateTime.tryParse(until)?.isAfter(now) == true);
}

/// Personal linked PC jobs and the owner's existing agent use separate APIs.
/// No notice text, account details or personal memo enters either queue.
class PcAgentPanel extends StatefulWidget {
  const PcAgentPanel({
    super.key,
    required this.event,
    required this.account,
    required this.cloud,
    required this.onExpired,
    this.onSnapshot,
  });

  final Json event;
  final Snapshot account;
  final Cloud cloud;
  final VoidCallback onExpired;
  final SnapshotUpdate? onSnapshot;

  @override
  State<PcAgentPanel> createState() => _PcAgentPanelState();
}

class _PcAgentPanelState extends PcMonitor<PcAgentPanel> {
  bool sending = false, sent = false;
  String? jobId, queuedState;

  @override
  Snapshot get current => widget.account;
  @override
  Cloud get cloud => widget.cloud;
  @override
  void expired() => widget.onExpired();
  String get id => widget.event['id'] as String? ?? '';
  Json? get job => current.jobFor(id);
  bool get linked => current.pcConnected && personalSource(widget.event);
  bool get personal => linked || job != null || jobId != null;
  Object? get state => queuedState ?? job?['state'];
  bool get ownerBusy =>
      current.pcAgent?['running'] == true ||
      current.pcAgent?['request'] == true;

  @override
  bool get waiting =>
      widget.onSnapshot != null &&
      (sent || (personal ? pcPending(state) : ownerBusy));

  @override
  bool receive(Snapshot previous, Snapshot next) {
    final event = next.eventById(id);
    if (event == null ||
        event['end'] != widget.event['end'] ||
        event['url'] != widget.event['url'] ||
        !(widget.onSnapshot?.call(previous, next) ?? false))
      return false;
    final incoming = next.jobFor(id);
    if (jobId != null && incoming?['jobId'] == jobId) {
      queuedState = null;
      if (!pcPending(incoming?['state'])) {
        sent = false;
        jobId = null;
      }
    } else if (sent && jobId == null) {
      final before = widget.event['analysis'];
      final after = event['analysis'];
      if (event['directUrl'] != widget.event['directUrl'] ||
          after is Map &&
              after['checked'] != null &&
              (before is! Map || before['checked'] != after['checked']))
        sent = false;
    }
    return true;
  }

  @override
  void didUpdateWidget(covariant PcAgentPanel oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.account.key != current.key || oldWidget.event['id'] != id) {
      sent = sending = false;
      jobId = queuedState = problem = checkedAt = null;
      attempts = 0;
    }
    if (oldWidget.account != current) schedule();
  }

  Future<void> enqueue() async {
    if (sending || checking || sent || !canQueuePc(widget.event)) return;
    final base = current;
    final usePersonal = linked;
    if (!usePersonal && (!base.hasPcAgent || ownerBusy)) return;
    if (usePersonal && (!canQueuePersonal(widget.event) || pcPending(state)))
      return;
    setState(() {
      sending = true;
      problem = null;
    });
    try {
      final result = await cloud.send(
        usePersonal ? 'pc' : 'agent',
        usePersonal
            ? {'action': 'queue', 'id': id}
            : {'action': 'run', 'mode': '', 'id': id},
        base.key,
      );
      if (!mounted || current != base) return;
      if (result['ok'] == false ||
          result['error'] != null ||
          usePersonal &&
              (result['ok'] != true ||
                  result['jobId'] is! String ||
                  (result['jobId'] as String).isEmpty ||
                  !pcStates.containsKey(result['state']))) {
        throw const CloudError('PC 분석 요청을 확인할 수 없습니다.');
      }
      if (usePersonal) {
        jobId = result['jobId'];
        queuedState = result['state'];
      }
      attempts = 0;
      sent = true;
      schedule();
    } on CloudError catch (e) {
      if (!mounted || current != base) return;
      if (e.status == 401) return expired();
      problem = e.message;
    } catch (_) {
      problem = 'PC 분석 요청을 확인할 수 없습니다.';
    } finally {
      if (mounted && current == base) setState(() => sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!personal && !current.hasPcAgent) return const SizedBox.shrink();
    final event = widget.event;
    final stored = event['analysis'];
    final eligible =
        canQueuePc(event) &&
        (personal
            ? linked && canQueuePersonal(event)
            : event['lookup'] is Map || event['cues'] is List || stored is Map);
    if (!personal && !eligible && stored is! Map)
      return const SizedBox.shrink();
    final old = stored is Map ? stored : const {};
    final status = old['status'];
    final labels = old['labels'];
    final description = const {
      'matched': '참여 조건 일치',
      'review': '원문과 대조 필요',
      'offline': 'Ollama 연결 대기',
      'error': '재시도 필요',
      'links_only': '링크 확인만 수행',
    }[status];
    final label = pcStates[state];
    final lastCheck = pcTime(personal ? (job?['checked']) : old['checked']);
    final active = personal ? pcPending(state) : ownerBusy;
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text(personal ? '내 PC · 응모 링크 찾기' : 'PC 에이전트 · 응모 링크 찾기'),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(personal && label != null ? label : pcConnection(current)),
          if (personal && state == 'error' && queuedState == null)
            if (pcJobDetail(job) case final detail?) Text(detail),
        ],
      ),
      children: [
        if (personal) ...[
          if (label != null) Text(pcConnection(current)),
          if (linked)
            const Text('연동된 PC가 원래 공지에서 최종 응모 주소를 찾습니다. 편집한 공지는 보내지 않습니다.'),
        ] else ...[
          if (description != null) Text('최근 PC 분석 · $description'),
          if ((status == 'matched' || status == 'review') && labels is List)
            Text(labels.whereType<String>().take(12).join(' → ')),
          if (active) Text(ownerProgress(current)!),
          if (eligible)
            const Text(
              'PC에서 Ollama와 예약 작업이 실행될 때 원래 이벤트의 링크와 조건을 확인합니다. 편집한 공지는 보내지 않습니다.',
            ),
        ],
        if (lastCheck != null) Text('최근 분석 · $lastCheck'),
        if (sent)
          const Text('PC에 분석을 요청했습니다. 결과를 기다리고 있습니다.')
        else if (eligible && !active)
          OutlinedButton.icon(
            onPressed: sending || checking ? null : enqueue,
            icon: const Icon(Icons.computer),
            label: Text(
              sending
                  ? '요청 중…'
                  : personal
                  ? '최종 링크 탐색 요청'
                  : 'PC 분석 예약',
            ),
          ),
        controls(disabled: sending),
      ],
    );
  }
}
