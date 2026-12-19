import 'dart:async';
import 'package:flutter/material.dart';
import 'cloud.dart';

typedef SnapshotUpdate = bool Function(Snapshot previous, Snapshot next);

bool pcPending(Object? state) => state == 'queued' || state == 'running';
const pcStates = {
  'queued': 'PC 작업 대기 중',
  'running': 'PC에서 탐색 중',
  'verified': '링크 확인 완료',
  'review': '원문 대조 필요',
  'missing': '최종 링크 미확인',
  'error': '탐색 실패',
  'offline': 'PC 응답 없음',
  'expired': '요청 만료',
};

/// Show only known outcomes and tools. A provider may be the configured tool
/// even when the agent resolved the address from the original notice.
String? pcJobDetail(Json? job) {
  if (job == null) return null;
  final provider = job['provider'];
  if (job['state'] == 'error') {
    return switch (provider) {
      'model_timeout' => 'Ollama 응답 시간이 초과됐습니다. PC에서 모델 실행 상태를 확인한 뒤 다시 시도하세요.',
      'search_blocked' => '검색 서비스에 접근할 수 없습니다. PC의 네트워크와 검색 설정을 확인하세요.',
      'model_error' => 'Ollama 모델 오류입니다. PC에서 모델이 정상적으로 실행되는지 확인하세요.',
      _ => null,
    };
  }
  if (job['state'] != 'verified') return null;
  final method = switch (provider) {
    'duck' => 'Ollama 에이전트 · DuckDuckGo 검색 도구',
    'naver' => 'Ollama 에이전트 · 네이버 검색 도구',
    'ollama' => 'Ollama 에이전트 · Ollama 웹 검색 도구',
    'directory' => '공개 이벤트 목록과 대조',
    'source' => '공지 원문에서 확인',
    _ => null,
  };
  if (method == null) return null;
  final hops = job['hops'];
  return hops is int && hops >= 1 && hops <= 10
      ? '$method · ${hops}단계 경유'
      : method;
}

String? pcTime(Object? raw) {
  if (raw is! String) return null;
  final parsed = DateTime.tryParse(raw);
  if (parsed == null) return null;
  return parsed
      .toLocal()
      .toIso8601String()
      .substring(0, 16)
      .replaceFirst('T', ' ');
}

String? ownerProgress(Snapshot snapshot) {
  final queue = snapshot.pcAgent;
  if (queue == null) return null;
  if (queue['running'] != true)
    return queue['request'] == true ? 'PC 예약 대기 중' : null;
  final done = queue['done'], total = queue['total'];
  return done is int && total is int && total > 0
      ? 'PC 전체 진행 · $done / $total건'
      : 'PC 전체 작업 실행 중';
}

String pcConnection(Snapshot snapshot) {
  final seen = pcTime(snapshot.pcLinks?['lastSeen']);
  final state = snapshot.pcConnected ? '내 PC 연동됨' : 'PC 연결 상태 미확인';
  return seen == null ? state : '$state · 마지막 접속 $seen';
}

/// Refresh only while a visible screen is awaiting work. A manual refresh
/// resumes the bounded check window. Never retry a queue submission here.
abstract class PcMonitor<T extends StatefulWidget> extends State<T>
    with WidgetsBindingObserver {
  static const delays = [5, 10, 20, 40, 60];
  Timer? timer;
  int attempts = 0;
  bool checking = false;
  bool visible = true;
  String? problem;
  String? checkedAt;

  Snapshot get current;
  Cloud get cloud;
  bool get waiting;
  void expired();
  bool receive(Snapshot previous, Snapshot next);

  bool get foreground =>
      mounted && visible && ModalRoute.of(context)?.isCurrent == true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    schedule();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // A nested route (survey, proof or comments) may have hidden the screen
    // while a timer fired. Resume the same budget when it becomes visible.
    if (!foreground) {
      timer?.cancel();
    } else if (!checking && timer?.isActive != true) {
      schedule();
    }
  }

  @override
  void dispose() {
    timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    visible = state == AppLifecycleState.resumed;
    timer?.cancel();
    if (visible && waiting && foreground && attempts < delays.length) {
      refresh(automatic: true);
    }
  }

  void schedule() {
    timer?.cancel();
    if (!mounted || !visible || !waiting || attempts >= delays.length) return;
    timer = Timer(Duration(seconds: delays[attempts]), () {
      if (foreground && waiting) refresh(automatic: true);
    });
  }

  Future<void> refresh({bool automatic = false}) async {
    if (checking || !foreground) return;
    timer?.cancel();
    final previous = current;
    setState(() {
      checking = true;
      problem = null;
      attempts = automatic ? attempts + 1 : 0;
    });
    try {
      final next = await cloud.load(previous);
      if (!mounted || !foreground || previous != current) return;
      if (!receive(previous, next)) {
        attempts = delays.length;
        problem = '목록이 변경됐습니다. 이전 화면으로 돌아가 다시 확인하세요.';
        return;
      }
      checkedAt = TimeOfDay.now().format(context);
    } on CloudError catch (e) {
      if (!mounted || previous != current) return;
      if (e.status == 401) {
        attempts = delays.length;
        expired();
        return;
      }
      problem = e.message;
    } catch (_) {
      problem = '결과를 확인하지 못했습니다. 다시 시도하세요.';
    } finally {
      if (mounted) {
        setState(() => checking = false);
        schedule();
      }
    }
  }

  Widget controls({bool disabled = false}) => Column(
    children: [
      if (problem != null)
        Text(
          problem!,
          style: TextStyle(color: Theme.of(context).colorScheme.error),
        ),
      if (checkedAt != null) Text('결과 조회 · $checkedAt'),
      if (waiting && attempts >= delays.length && !checking)
        const Text('자동 확인을 마쳤습니다. 결과를 다시 확인해 주세요.'),
      TextButton.icon(
        icon: const Icon(Icons.refresh),
        label: Text(checking ? '결과 확인 중…' : '결과 새로고침'),
        onPressed: checking || disabled ? null : refresh,
      ),
    ],
  );
}
