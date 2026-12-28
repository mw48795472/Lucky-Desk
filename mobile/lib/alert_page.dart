import 'package:flutter/material.dart';

import 'cloud.dart';
import 'design.dart';

/// A sentence about alert settings typed into the home question box, not a
/// search for events. "알림톡" and "알림장" are names of products.
bool isAlertRequest(String text) =>
    RegExp(r'알림(?!\s*톡|장)|알람').hasMatch(text) &&
    RegExp(
      r'설정|상태|테스트|꺼|끄|켜|빼|제외|그만|중지|말고|받|보내|알려|추가|바꿔|변경|매\s*시간|주말|평일|하루|\d\s*시|아침|점심|저녁|만\s*$',
    ).hasMatch(text);

const alertPlans = {
  '매시간': [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21],
  '하루 1번': [9],
  '하루 2번': [9, 18],
  '하루 3번': [9, 13, 19],
};

String hourLabel(int h) => switch (h) {
  0 => '자정',
  12 => '낮 12시',
  < 12 => '오전 $h시',
  _ => '오후 ${h - 12}시',
};

/// KakaoTalk alert settings with a helper that understands sentences. The
/// server only proposes a change; it is saved when the person applies it.
class AlertPage extends StatefulWidget {
  const AlertPage({
    super.key,
    required this.cloud,
    required this.account,
    required this.open,
    this.request = '',
  });

  final Cloud cloud;
  final Snapshot account;
  final Future<void> Function(BuildContext, String) open;

  /// A sentence from the home question box, asked right away.
  final String request;

  @override
  State<AlertPage> createState() => _AlertPageState();
}

class _AlertPageState extends State<AlertPage> {
  late final chat = TextEditingController(text: widget.request);
  Json? status;
  Json? answer;
  Set<String> choices = {};
  Set<int> hours = {};
  bool weekend = true, busy = false;
  String? error, notice;

  bool get connected => status?['connected'] == true;
  bool get enabled => connected && status?['enabled'] == true;

  /// An older web version has no schedule settings yet.
  bool get supported => status?['hours'] is List;

  Map<String, String> get labels => {
    if (status?['labels'] case final Map m)
      for (final MapEntry(:key, :value) in m.entries) '$key': '$value',
  };

  @override
  void initState() {
    super.initState();
    start();
  }

  @override
  void dispose() {
    chat.dispose();
    super.dispose();
  }

  Future<void> start() async {
    await call({'action': 'status'});
    if (widget.request.isNotEmpty && connected && supported) await askHelper();
  }

  void show(Json value) {
    status = value;
    answer = value['answer'] is Map ? Json.from(value['answer'] as Map) : null;
    choices = {
      if (value['choices'] case final List list) ...list.whereType<String>(),
    };
    hours = {if (value['hours'] case final List list) ...list.whereType<int>()};
    weekend = value['weekend'] != false;
  }

  Future<void> call(Json body, {String? done}) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = notice = null;
    });
    try {
      final value = await widget.cloud.send('kakao', body, widget.account.key);
      if (!mounted) return;
      setState(() {
        show(value);
        notice = done;
      });
    } on CloudError catch (e) {
      if (mounted) setState(() => error = e.message);
    } catch (_) {
      if (mounted) setState(() => error = '연결하지 못했습니다. 잠시 뒤 다시 시도하세요.');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> askHelper() async {
    final text = chat.text.trim();
    if (text.isEmpty) return;
    FocusScope.of(context).unfocus();
    await call({'action': 'chat', 'text': text});
  }

  Future<void> apply(String kind, Json change) async {
    await switch (kind) {
      'options' => call({
        ...change,
        'action': 'options',
        'enable': true,
      }, done: '알림 설정을 바꿨어요.'),
      'pause' => call({'action': 'pause'}, done: '자동 알림을 껐어요.'),
      'resume' => call({'action': 'resume'}, done: '자동 알림을 켰어요.'),
      _ => call({'action': 'test'}, done: '카카오톡에서 테스트 메시지를 확인하세요.'),
    };
    if (mounted && error == null) chat.clear();
  }

  Future<void> save() => call({
    'action': 'options',
    'choices': [
      for (final key in labels.keys)
        if (choices.contains(key)) key,
    ],
    'hours': hours.toList()..sort(),
    'weekend': weekend,
  }, done: '알림 설정을 저장했어요.');

  Widget helper() {
    final reply = answer;
    final kind = (reply?['kind'] ?? '').toString();
    final label = const {
      'options': '이대로 적용',
      'pause': '모두 끄기',
      'resume': '켜기',
      'test': '테스트 보내기',
    }[kind];
    return Card(
      color: mint,
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              key: const Key('alert-chat'),
              controller: chat,
              maxLength: 300,
              onSubmitted: (_) => askHelper(),
              decoration: InputDecoration(
                counterText: '',
                labelText: '알림 도우미에게 말하기',
                hintText: '아침 9시와 저녁 6시에만 알림 보내줘',
                suffixIcon: IconButton(
                  tooltip: '알림 도우미에게 물어보기',
                  onPressed: busy ? null : askHelper,
                  icon: const Icon(Icons.arrow_forward),
                ),
              ),
            ),
            if (reply != null) ...[
              const SizedBox(height: 10),
              Text((reply['reply'] ?? '').toString()),
              if (label != null)
                Align(
                  alignment: Alignment.centerRight,
                  child: FilledButton(
                    onPressed: busy
                        ? null
                        : () => apply(
                            kind,
                            reply['change'] is Map
                                ? Json.from(reply['change'] as Map)
                                : const {},
                          ),
                    child: Text(label),
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }

  List<Widget> form() => [
    helper(),
    const SizedBox(height: 16),
    Text('받을 알림', style: Theme.of(context).textTheme.titleSmall),
    for (final MapEntry(:key, :value) in labels.entries)
      CheckboxListTile(
        contentPadding: EdgeInsets.zero,
        controlAffinity: ListTileControlAffinity.leading,
        title: Text(value),
        value: choices.contains(key),
        onChanged: busy
            ? null
            : (on) => setState(
                () => on == true ? choices.add(key) : choices.remove(key),
              ),
      ),
    const SizedBox(height: 8),
    Text('알림 시각', style: Theme.of(context).textTheme.titleSmall),
    Wrap(
      spacing: 6,
      children: [
        for (final MapEntry(:key, :value) in alertPlans.entries)
          ChoiceChip(
            label: Text(key),
            selected: hours.length == value.length && hours.containsAll(value),
            onSelected: busy
                ? null
                : (_) => setState(() => hours = value.toSet()),
          ),
      ],
    ),
    ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text('시각 직접 고르기'),
      children: [
        Wrap(
          spacing: 6,
          children: [
            for (var h = 0; h < 24; h++)
              FilterChip(
                label: Text(hourLabel(h)),
                selected: hours.contains(h),
                onSelected: busy
                    ? null
                    : (on) =>
                          setState(() => on ? hours.add(h) : hours.remove(h)),
              ),
          ],
        ),
      ],
    ),
    SwitchListTile(
      contentPadding: EdgeInsets.zero,
      title: const Text('주말에도 받기'),
      value: weekend,
      onChanged: busy ? null : (on) => setState(() => weekend = on),
    ),
    FilledButton(
      onPressed: busy || choices.isEmpty || hours.isEmpty ? null : save,
      child: const Text('설정 저장'),
    ),
    Wrap(
      spacing: 6,
      children: [
        TextButton(
          onPressed: busy ? null : () => apply('test', const {}),
          child: const Text('테스트 1건 보내기'),
        ),
        TextButton(
          onPressed: busy
              ? null
              : () => apply(enabled ? 'pause' : 'resume', const {}),
          child: Text(enabled ? '일시 정지' : '알림 켜기'),
        ),
      ],
    ),
    const Text(
      '고른 시각의 5분 무렵, 새 소식이 있을 때만 한 번에 보내요. 마감·발표·결과 확인은 그날 첫 알림에만 들어가요. 카카오톡에는 건수와 웹 주소만 보내요.',
    ),
  ];

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('카카오톡 알림')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (busy) const LinearProgressIndicator(),
          if (status != null)
            Text(
              enabled
                  ? '자동 알림 켜짐'
                  : connected
                  ? '일시 정지'
                  : '연결 전',
              style: const TextStyle(fontWeight: FontWeight.w800, color: pine),
            ),
          if (error ?? notice case final String text)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Semantics(liveRegion: true, child: Text(text)),
            ),
          if (status == null && !busy)
            OutlinedButton(onPressed: start, child: const Text('다시 불러오기'))
          else if (status != null && !connected) ...[
            const Text(
              '내 카카오톡으로 새 이벤트, 마감, 발표일을 알려 드려요. 카카오 계정 연결은 웹에서 한 번만 하면 돼요.',
            ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: () => widget.open(context, '$origin/#kakao'),
              child: const Text('웹에서 카카오 연결하기'),
            ),
            TextButton(
              onPressed: busy ? null : start,
              child: const Text('연결했어요 · 새로고침'),
            ),
          ] else if (status != null && !supported)
            const Text('웹이 새 버전으로 바뀌면 여기에서 시각과 요일을 고를 수 있어요.')
          else if (status != null)
            ...form(),
        ],
      ),
    ),
  );
}
