import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'auto_entry.dart';
import 'cloud.dart';

typedef Browse = Future<void> Function(BuildContext context, String address);

/// Fill one event's form the user picked. The default opens the filled form
/// so the user checks it and submits there.
class AutoEntryPage extends StatefulWidget {
  final Json event;
  final Browse open;
  final Future<void> Function() onEntered;
  final EntryStore? store;
  final Fetch fetch;
  final MethodChannel browser;
  const AutoEntryPage({
    super.key,
    required this.event,
    required this.open,
    required this.onEntered,
    this.store,
    this.fetch = httpFetch,
    this.browser = const MethodChannel('app.luckbunny/browser'),
  });
  @override
  State<AutoEntryPage> createState() => _AutoEntryPageState();
}

class _AutoEntryPageState extends State<AutoEntryPage> {
  late final store = widget.store ?? EntryStore();
  EntryProfile profile = const EntryProfile({});
  EntryForm? form;
  String? hold;
  final answers = <String, Object>{};
  bool consent = false, busy = false, opened = false, done = false;
  String status = '';
  String get title => widget.event['title']?.toString() ?? '';

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    setState(() {
      form = null;
      hold = null;
    });
    try {
      profile = await store.profile();
      final f = await loadForm(widget.event, fetch: widget.fetch);
      answers.clear();
      for (final q in f.questions) {
        if (q.profile.isNotEmpty && profile[q.profile].isNotEmpty)
          answers[q.id] = profile[q.profile];
      }
      if (mounted) setState(() => form = f);
    } on Hold catch (e) {
      await store.record(title, 'held', e.message);
      if (mounted) setState(() => hold = e.message);
    } catch (_) {
      if (mounted) setState(() => hold = '폼을 읽지 못했어요. 직접 응모해 주세요.');
    }
  }

  Future<void> act(Future<void> Function() task) async {
    if (busy) return;
    setState(() {
      busy = true;
      status = '';
    });
    try {
      await task();
    } on Hold catch (e) {
      await store.record(title, 'held', e.message);
      status = e.message;
    } on CloudError catch (e) {
      status = e.message;
    } catch (_) {
      status = '처리하지 못했어요. 폼에서 직접 응모해 주세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> openFilled() => act(() async {
    final f = form!;
    if (f.naver) {
      try {
        await widget.browser.invokeMethod<void>(
          'naver',
          naverPayload(f, answers),
        );
      } on Hold {
        rethrow;
      } catch (_) {
        throw const Hold('네이버폼을 열지 못했어요. 직접 응모해 주세요.');
      }
      status = '네이버폼 빈칸을 채웠어요. 선택 문항과 동의는 폼에서 직접 고르고 제출하세요.';
    } else {
      final r = googlePrefill(f, answers, consent: consent);
      if (!mounted) return;
      await widget.open(context, r.url);
      status = [
        if (r.missing.isNotEmpty) '필수 문항 ${r.missing.length}개는 폼에서 채워 주세요.',
        '폼에서 내용을 확인하고 제출하세요.',
      ].join(' ');
    }
    await store.record(title, 'opened');
    opened = true;
  });

  Future<void> submitNow() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('바로 제출할까요?'),
        content: Text('‘${form!.title}’ 구글폼에 지금 입력한 내용으로 제출합니다.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('제출'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await act(() async {
      status = '제출 중… (요청 간격을 두고 보냅니다)';
      setState(() {});
      await googleSubmit(
        form!,
        answers,
        profile: profile,
        consent: consent,
        fetch: widget.fetch,
      );
      await store.record(title, 'submitted');
      await finish();
      status = '제출했어요. 응모 완료로 기록했습니다.';
    });
  }

  Future<void> finish() async {
    await widget.onEntered();
    done = true;
  }

  Future<void> markDone() => act(() async {
    await finish();
    await store.record(title, 'submitted', '사용자가 직접 제출');
    status = '응모 완료로 기록했어요.';
  });

  Widget question(EntryQuestion q) {
    final label = q.title.isEmpty ? '(제목 없음)' : q.title;
    final star = q.required ? ' *' : '';
    switch (q.kind) {
      case Kind.manual:
        return ListTile(
          dense: true,
          leading: const Icon(Icons.touch_app_outlined),
          title: Text('$label$star'),
          subtitle: const Text('폼에서 직접 입력'),
        );
      case Kind.consent:
        return ListTile(
          dense: true,
          leading: const Icon(Icons.verified_user_outlined),
          title: Text('$label$star'),
          subtitle: const Text('아래 동의에 체크하면 ‘동의’를 선택해요'),
        );
      case Kind.text:
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: TextFormField(
            initialValue: answers[q.id] as String? ?? '',
            maxLength: 1000,
            minLines: 1,
            maxLines: q.type == 'SHORT_TEXT' || q.profile.isNotEmpty ? 1 : 4,
            enabled: !busy && !done,
            decoration: InputDecoration(
              labelText: '$label$star',
              helperText: q.profile.isNotEmpty ? '내 정보에서 채움' : null,
            ),
            onChanged: (v) => answers[q.id] = v,
          ),
        );
      case Kind.choice:
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: 6),
          child: DropdownButtonFormField<String>(
            isExpanded: true,
            value: answers[q.id] as String?,
            decoration: InputDecoration(labelText: '$label$star'),
            items: [
              const DropdownMenuItem(value: '', child: Text('선택 안 함')),
              for (final o in q.options)
                DropdownMenuItem(
                  value: o,
                  child: Text(o, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: busy || done
                ? null
                : (v) => setState(() => answers[q.id] = v ?? ''),
          ),
        );
      case Kind.multi:
        final picked = (answers[q.id] as List<String>?) ?? <String>[];
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text('$label$star'),
            ),
            for (final o in q.options)
              CheckboxListTile(
                dense: true,
                value: picked.contains(o),
                title: Text(o),
                onChanged: busy || done
                    ? null
                    : (on) => setState(() {
                        answers[q.id] = [
                          for (final x in q.options)
                            if (x == o ? on == true : picked.contains(x)) x,
                        ];
                      }),
              ),
          ],
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    final f = form;
    final hasConsent = f?.questions.any((q) => q.kind == Kind.consent) ?? false;
    return Scaffold(
      appBar: AppBar(
        title: const Text('자동 응모'),
        actions: [
          IconButton(
            tooltip: '내 정보와 응모 기록',
            icon: const Icon(Icons.badge_outlined),
            onPressed: () async {
              await Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => EntryProfilePage(store: store),
                ),
              );
              if (mounted && !done) await load();
            },
          ),
        ],
      ),
      body: hold != null
          ? ListView(
              padding: const EdgeInsets.all(20),
              children: [
                Text(title, style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 12),
                Text(hold!),
                const SizedBox(height: 12),
                const Text(
                  '보류 사유는 내 정보 → 응모 기록에 남아요.',
                  style: TextStyle(color: Colors.black54),
                ),
              ],
            )
          : f == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              children: [
                Text(title, style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 4),
                Text('제출할 곳 · ${f.title} (${Uri.parse(f.url).host})'),
                if (f.naver)
                  const Text(
                    '네이버폼은 앱 안에서 열어 빈칸만 채워요. 선택·동의·제출은 직접 해 주세요.',
                    style: TextStyle(color: Colors.black54),
                  ),
                const Divider(),
                for (final q in f.questions) question(q),
                if (hasConsent)
                  CheckboxListTile(
                    value: consent,
                    title: const Text('이 폼의 개인정보 수집·이용 안내를 읽었고 동의합니다.'),
                    onChanged: busy || done
                        ? null
                        : (v) => setState(() => consent = v == true),
                  ),
                if (f.emailField)
                  const Text('이메일을 수집하는 폼이에요. 바로 제출하면 내 정보의 이메일을 사용해요.'),
                if (f.captcha) const Text('사람 확인(CAPTCHA)이 있어 직접 제출만 가능해요.'),
                const SizedBox(height: 12),
                if (!done) ...[
                  FilledButton.icon(
                    onPressed: busy ? null : openFilled,
                    icon: const Icon(Icons.open_in_new),
                    label: Text(
                      f.naver ? '네이버폼에 채우기 · 제출 전 확인' : '채워서 열기 · 제출 전 확인',
                    ),
                  ),
                  if (profile.autoSubmit && !f.naver && !f.captcha)
                    OutlinedButton.icon(
                      onPressed: busy ? null : submitNow,
                      icon: const Icon(Icons.send),
                      label: const Text('바로 제출'),
                    ),
                  if (opened)
                    OutlinedButton.icon(
                      onPressed: busy ? null : markDone,
                      icon: const Icon(Icons.check),
                      label: const Text('제출했어요 · 응모 완료로 기록'),
                    ),
                ],
                if (status.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      status,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                const SizedBox(height: 12),
                const Text(
                  '로그인·사람 확인·여러 폼 선택이 필요하면 자동으로 하지 않아요. 내 정보는 이 휴대폰에만 저장돼요.',
                  style: TextStyle(color: Colors.black54),
                ),
              ],
            ),
    );
  }
}

class EntryProfilePage extends StatefulWidget {
  final EntryStore store;
  const EntryProfilePage({super.key, required this.store});
  @override
  State<EntryProfilePage> createState() => _EntryProfilePageState();
}

class _EntryProfilePageState extends State<EntryProfilePage> {
  final fields = {
    for (final (key, _, _) in profileFields) key: TextEditingController(),
  };
  bool autoSubmit = false, ready = false;
  List<EntryLog> log = [];

  @override
  void initState() {
    super.initState();
    () async {
      final p = await widget.store.profile();
      final l = await widget.store.log();
      if (!mounted) return;
      setState(() {
        for (final e in fields.entries) e.value.text = p[e.key];
        autoSubmit = p.autoSubmit;
        log = l;
        ready = true;
      });
    }();
  }

  @override
  void dispose() {
    for (final c in fields.values) c.dispose();
    super.dispose();
  }

  Future<void> save() async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      final p = EntryProfile.input({
        for (final e in fields.entries) e.key: e.value.text,
      }, autoSubmit);
      await widget.store.saveProfile(p);
      messenger.showSnackBar(const SnackBar(content: Text('내 정보를 저장했어요.')));
    } on CloudError catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message)));
    } catch (_) {
      messenger.showSnackBar(const SnackBar(content: Text('저장하지 못했어요.')));
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('내 정보와 응모 기록')),
    body: !ready
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
            children: [
              const Text(
                '이 휴대폰의 앱 저장소에만 보관하고 웹앱이나 PC로 보내지 않아요. 폼의 이름·연락처 같은 칸에 사용해요.',
              ),
              for (final (key, label, size) in profileFields)
                TextField(
                  controller: fields[key],
                  maxLength: size,
                  keyboardType: key == 'phone'
                      ? TextInputType.phone
                      : key == 'email'
                      ? TextInputType.emailAddress
                      : TextInputType.text,
                  decoration: InputDecoration(labelText: label),
                ),
              SwitchListTile(
                value: autoSubmit,
                title: const Text('구글폼 바로 제출 허용'),
                subtitle: const Text(
                  '기본은 제출 전 확인이에요. 켜도 매번 확인 창이 떠요. 네이버폼은 항상 직접 제출해요.',
                ),
                onChanged: (v) => setState(() => autoSubmit = v),
              ),
              FilledButton(onPressed: save, child: const Text('저장')),
              const Divider(height: 32),
              Text('응모 기록', style: Theme.of(context).textTheme.titleMedium),
              if (log.isEmpty) const Text('아직 기록이 없어요.'),
              for (final r in log)
                ListTile(
                  dense: true,
                  title: Text(
                    '${EntryLog.labels[r.result] ?? r.result} · ${r.title}',
                  ),
                  subtitle: Text(
                    [r.at, if (r.reason.isNotEmpty) r.reason].join(' · '),
                  ),
                ),
            ],
          ),
  );
}
