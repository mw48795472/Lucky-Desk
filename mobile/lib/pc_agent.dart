import 'package:flutter/material.dart';
import 'cloud.dart';

/// Owner-only PC queue, independent of the reviewed text sent for mobile AI.
/// Never request analysis on page load. The web worker only accepts event IDs.
class PcAgentPanel extends StatefulWidget {
  const PcAgentPanel({
    super.key,
    required this.event,
    required this.account,
    required this.cloud,
    required this.onExpired,
  });

  final Json event;
  final Snapshot account;
  final Cloud cloud;
  final VoidCallback onExpired;

  @override
  State<PcAgentPanel> createState() => _PcAgentPanelState();
}

class _PcAgentPanelState extends State<PcAgentPanel> {
  bool sending = false;
  bool sent = false;
  String? error;

  Future<void> enqueue() async {
    final id = widget.event['id'];
    if (sending || sent || id is! String || id.trim().isEmpty) return;
    setState(() {
      sending = true;
      error = null;
    });
    try {
      final result = await widget.cloud.send('agent', {
        'action': 'run',
        'mode': '',
        'id': id,
      }, widget.account.key);
      if (!mounted) return;
      if (result['ok'] == false || result['error'] != null) {
        throw const CloudError('PC 분석 요청을 확인할 수 없습니다.');
      }
      setState(() => sent = true);
    } on CloudError catch (e) {
      if (!mounted) return;
      if (e.status == 401) {
        widget.onExpired();
        return;
      }
      setState(() => error = e.message);
    } catch (_) {
      if (mounted) setState(() => error = 'PC 분석 요청을 확인할 수 없습니다.');
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.account.hasPcAgent) return const SizedBox.shrink();
    final event = widget.event;
    final id = event['id'];
    final stored = event['analysis'];
    final eligible =
        id is String &&
        id.trim().isNotEmpty &&
        event['state'] == 'open' &&
        event['closed'] != true &&
        event['end'] is String &&
        (event['end'] as String).isNotEmpty &&
        (event['lookup'] is Map || event['cues'] is List || stored is Map);
    if (!eligible && stored is! Map) return const SizedBox.shrink();
    final status = stored is Map ? stored['status'] : null;
    final labels = stored is Map ? stored['labels'] : null;
    final state = const {
      'matched': '참여 조건 일치',
      'review': '원문과 대조 필요',
      'offline': 'Ollama 연결 대기',
      'error': '재시도 필요',
    }[status];
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text('PC 에이전트 · 응모 링크 찾기'),
      children: [
        if (state != null) Text('최근 PC 분석 · $state'),
        if ((status == 'matched' || status == 'review') && labels is List)
          Text(labels.whereType<String>().take(12).join(' → ')),
        if (eligible) ...[
          const Text(
            'PC에서 Ollama와 예약 작업이 실행될 때 원래 이벤트의 응모 링크와 조건을 확인합니다. 위에서 편집한 공지는 보내지 않습니다.',
          ),
          if (sent)
            const Text('PC에 분석을 요청했습니다. 처리 후 목록을 새로고침하면 결과가 반영됩니다.')
          else
            OutlinedButton.icon(
              onPressed: sending ? null : enqueue,
              icon: const Icon(Icons.computer),
              label: Text(sending ? '요청 중…' : 'PC 분석 예약'),
            ),
          if (error != null)
            Text(
              error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
        ],
      ],
    );
  }
}
