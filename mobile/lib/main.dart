import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'account.dart';
import 'cloud.dart';

const pine = Color(0xff00694e);
const mint = Color(0xffd9f6e8);
const ink = Color(0xff17392e);

void main() => runApp(const Bunny());

class Bunny extends StatelessWidget {
  const Bunny({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Luck Bunny',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: pine, primary: pine),
      scaffoldBackgroundColor: const Color(0xfff5f8f6),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(
          borderSide: BorderSide.none,
          borderRadius: BorderRadius.circular(16),
        ),
      ),
    ),
    home: const Desk(),
  );
}

Future<void> browse(BuildContext context, String address) async {
  try {
    final uri = Uri.parse(address);
    if (!['https', 'http'].contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty)
      throw const FormatException();
    await const MethodChannel(
      'app.luckbunny/browser',
    ).invokeMethod('open', uri.toString());
  } catch (_) {
    if (context.mounted)
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('링크를 열 수 없습니다.')));
  }
}

class Desk extends StatefulWidget {
  final Transport? transport;
  const Desk({super.key, this.transport});
  @override
  State<Desk> createState() => _DeskState();
}

class _DeskState extends State<Desk> with WidgetsBindingObserver {
  final session = Session();
  late final cloud = Cloud(widget.transport ?? session.send);
  final user = TextEditingController(),
      password = TextEditingController(),
      query = TextEditingController();
  Snapshot? snapshot;
  bool busy = false, stale = false;
  String error = '', filter = '전체';
  int page = 0;
  DateTime? synced;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    for (final c in [user, password, query]) {
      c.dispose();
    }
    session.clear();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed &&
        snapshot != null &&
        ModalRoute.of(context)?.isCurrent == true) {
      refresh();
    }
  }

  void reset() {
    session.clear();
    snapshot = null;
    query.clear();
    user.clear();
    password.clear();
    page = 0;
    filter = '전체';
    synced = null;
    stale = false;
  }

  Future<void> run(Future<void> Function() action) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      await action();
    } catch (e) {
      if (!mounted) return;
      if (e is CloudError && e.status == 401) {
        reset();
      }
      error = e is CloudError ? e.message : '웹앱 데이터를 확인할 수 없습니다.';
      if (snapshot != null) {
        stale = true;
        error += ' 새로고침 후 기록을 확인하세요.';
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void accept(Snapshot value) {
    snapshot = value;
    stale = false;
    synced = DateTime.now();
  }

  Future<void> refresh() => run(() async {
    accept(await cloud.load(snapshot));
  });
  void login() => run(() async {
    session.clear();
    final secret = password.text;
    password.clear();
    accept(await cloud.login(user.text, secret));
  });
  void logout() => run(() async {
    try {
      await cloud.send('logout', {}, snapshot!.key);
    } finally {
      if (mounted) reset();
    }
  });
  Future<void> accountSettings() async {
    if (busy) return;
    if (snapshot?.account.isEmpty == true) {
      await browse(context, '$origin/#password');
      return;
    }
    password.clear();
    if (snapshot == null) session.clear();
    setState(() => error = '');
    final outcome = await Navigator.push<AccountOutcome>(
      context,
      MaterialPageRoute(
        builder: (_) => AccountPage(
          cloud: cloud,
          account: snapshot,
          loginId: user.text.trim(),
        ),
      ),
    );
    if (!mounted || outcome == null) return;
    if (outcome == AccountOutcome.expired ||
        outcome == AccountOutcome.changed) {
      setState(reset);
    }
    final message = switch (outcome) {
      AccountOutcome.expired => '세션이 만료됐습니다. 다시 로그인하세요.',
      AccountOutcome.recovered || AccountOutcome.changed => '새 비밀번호로 로그인하세요.',
      AccountOutcome.emailRequested => '등록된 소유자 이메일로만 복구 링크를 보냅니다. 메일함을 확인하세요.',
    };
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> edit(Json e) async {
    final base = snapshot!;
    final changes = await showModalBottomSheet<Json>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (context) => Editor(event: e),
    );
    if (!mounted || changes == null) return;
    await run(() async {
      await cloud.mark(base, e['id'], changes);
      accept(await cloud.load(base));
      if (mounted)
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('웹앱에 저장했습니다.')));
    });
  }

  Widget signIn() => Center(
    child: SingleChildScrollView(
      padding: const EdgeInsets.all(26),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 430),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Image.asset('assets/bunny.png', height: 104),
            const Text(
              'Luck Bunny',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: pine,
                fontSize: 33,
                fontWeight: FontWeight.w900,
              ),
            ),
            const Text('웹에서 쓰던 계정으로 이어서 관리하세요.', textAlign: TextAlign.center),
            const SizedBox(height: 32),
            TextField(
              controller: user,
              autocorrect: false,
              enableSuggestions: false,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: '아이디 또는 이메일'),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: password,
              obscureText: true,
              onSubmitted: (_) => login(),
              decoration: const InputDecoration(labelText: '비밀번호'),
            ),
            const SizedBox(height: 20),
            FilledButton(
              onPressed: busy ? null : login,
              style: FilledButton.styleFrom(minimumSize: const Size(0, 52)),
              child: const Text('로그인'),
            ),
            Wrap(
              alignment: WrapAlignment.center,
              spacing: 16,
              children: [
                TextButton(
                  onPressed: busy ? null : accountSettings,
                  child: const Text('계정 복구'),
                ),
                TextButton(
                  onPressed: () => browse(context, '$origin/#signup'),
                  child: const Text('웹에서 회원가입'),
                ),
              ],
            ),
            const Text(
              '앱을 완전히 종료하면 다시 로그인해야 합니다.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12),
            ),
          ],
        ),
      ),
    ),
  );
  @override
  Widget build(BuildContext context) {
    final data = snapshot;
    return Scaffold(
      appBar: data == null
          ? null
          : AppBar(
              backgroundColor: Colors.transparent,
              title: Row(
                children: [
                  Image.asset('assets/bunny.png', height: 34),
                  const Text(
                    ' Luck Bunny',
                    style: TextStyle(fontWeight: FontWeight.w900, color: pine),
                  ),
                ],
              ),
              actions: [
                IconButton(
                  onPressed: busy ? null : refresh,
                  tooltip: '새로고침',
                  icon: const Icon(Icons.refresh),
                ),
                IconButton(
                  onPressed: () => browse(context, origin),
                  tooltip: '웹앱 열기',
                  icon: const Icon(Icons.open_in_new),
                ),
                IconButton(
                  onPressed: busy ? null : logout,
                  tooltip: '로그아웃',
                  icon: const Icon(Icons.logout),
                ),
              ],
            ),
      body: SafeArea(
        child: Column(
          children: [
            if (busy) const LinearProgressIndicator(),
            if (error.isNotEmpty)
              Padding(
                padding: const EdgeInsets.all(12),
                child: Text(error, style: const TextStyle(color: Colors.red)),
              ),
            Expanded(child: data == null ? signIn() : dashboard(data)),
          ],
        ),
      ),
      bottomNavigationBar: data == null
          ? null
          : NavigationBar(
              selectedIndex: page,
              onDestinationSelected: (i) => setState(() {
                page = i;
                filter = '전체';
                query.clear();
              }),
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.local_activity_outlined),
                  label: '이벤트',
                ),
                NavigationDestination(
                  icon: Icon(Icons.bookmark_outline),
                  label: '저장',
                ),
                NavigationDestination(
                  icon: Icon(Icons.emoji_events_outlined),
                  label: '응모 기록',
                ),
              ],
            ),
    );
  }

  Widget dashboard(Snapshot data) {
    final events = data.events;
    final played = events.where((e) => e['state'] != 'open').length;
    final won = events.where((e) => e['state'] == 'won').length;
    final items = events.where((e) {
      if (page == 1 && e['saved'] != true || page == 2 && e['state'] == 'open')
        return false;
      if (filter == '진행 중' && e['closed'] == true) return false;
      if (states.containsKey(filter) && e['state'] != filter) return false;
      return ['title', 'host', 'prize'].any(
        (k) => (e[k] ?? '').toString().toLowerCase().contains(
          query.text.trim().toLowerCase(),
        ),
      );
    }).toList();
    return RefreshIndicator(
      onRefresh: refresh,
      child: ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        itemCount: items.length + 1,
        itemBuilder: (context, i) {
          if (i == 0)
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: pine,
                    borderRadius: BorderRadius.circular(24),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${data.account.isEmpty ? "내 계정" : data.account}   ·   ${TimeOfDay.fromDateTime(synced!).format(context)} 동기화',
                        style: const TextStyle(color: mint),
                      ),
                      TextButton.icon(
                        style: TextButton.styleFrom(
                          foregroundColor: Colors.white,
                          padding: EdgeInsets.zero,
                        ),
                        icon: const Icon(Icons.manage_accounts_outlined),
                        onPressed: busy ? null : accountSettings,
                        label: Text(
                          data.account.isEmpty ? '웹에서 비밀번호 설정' : '계정 설정',
                        ),
                      ),
                      Text(
                        '응모 $played건    당첨 $won건',
                        style: const TextStyle(
                          fontWeight: FontWeight.bold,
                          color: Colors.white,
                          fontSize: 23,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                TextField(
                  controller: query,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(
                    prefixIcon: Icon(Icons.search),
                    hintText: '이벤트, 주최사, 경품 검색',
                  ),
                ),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      for (final k in [
                        '전체',
                        if (page != 2) '진행 중',
                        if (page != 2) 'open',
                        'entered',
                        'won',
                        'lost',
                      ])
                        Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text(states[k] ?? k),
                            selected: filter == k,
                            showCheckmark: false,
                            selectedColor: mint,
                            onSelected: (_) => setState(() => filter = k),
                          ),
                        ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Text(
                    items.isEmpty ? '해당하는 이벤트가 없습니다.' : '${items.length}개 이벤트',
                    style: const TextStyle(
                      color: ink,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            );
          final e = items[i - 1];
          return Card(
            color: Colors.white,
            elevation: 0,
            margin: const EdgeInsets.only(bottom: 10),
            child: ListTile(
              contentPadding: const EdgeInsets.symmetric(
                horizontal: 16,
                vertical: 8,
              ),
              title: Text(
                e['title'] ?? '',
                style: const TextStyle(fontWeight: FontWeight.bold, color: ink),
              ),
              subtitle: Text(
                [
                  e['host'],
                  e['end'],
                  states[e['state']],
                ].whereType<String>().where((s) => s.isNotEmpty).join(' · '),
              ),
              trailing: Icon(
                e['saved'] == true ? Icons.bookmark : Icons.chevron_right,
                color: pine,
              ),
              onTap: busy || stale ? null : () => edit(e),
            ),
          );
        },
      ),
    );
  }
}

class Editor extends StatefulWidget {
  final Json event;
  const Editor({super.key, required this.event});
  @override
  State<Editor> createState() => _EditorState();
}

class _EditorState extends State<Editor> {
  late final e = widget.event;
  late final memo = TextEditingController(text: e['memo'] ?? '');
  late String state = e['state'];
  late bool saved = e['saved'] == true;
  @override
  void dispose() {
    memo.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final address = [
      e['directUrl'],
      e['url'],
    ].whereType<String>().where((s) => s.isNotEmpty).firstOrNull;
    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        20,
        16,
        20,
        24 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: SafeArea(
        top: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    e['title'],
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                IconButton(
                  tooltip: '저장 표시',
                  onPressed: () => setState(() => saved = !saved),
                  icon: Icon(
                    saved ? Icons.bookmark : Icons.bookmark_outline,
                    color: pine,
                  ),
                ),
              ],
            ),
            for (final k in ['host', 'prize', 'steps', 'details'])
              if ((e[k] ?? '').toString().isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: SelectableText(e[k].toString()),
                ),
            if (address != null)
              OutlinedButton.icon(
                onPressed: () => browse(context, address),
                label: Text('링크 열기 · ${Uri.tryParse(address)?.host ?? ""}'),
                icon: const Icon(Icons.open_in_new),
              ),
            Wrap(
              spacing: 6,
              children: [
                for (final k in states.keys)
                  ChoiceChip(
                    label: Text(states[k]!),
                    selected: state == k,
                    onSelected: (_) => setState(() => state = k),
                  ),
              ],
            ),
            TextField(
              controller: memo,
              maxLength: 2000,
              maxLines: 3,
              decoration: const InputDecoration(labelText: '개인 메모'),
            ),
            FilledButton(
              onPressed: () {
                final changes = <String, dynamic>{
                  if (state != e['state']) 'state': state,
                  if (memo.text != (e['memo'] ?? '')) 'memo': memo.text,
                  if (saved != (e['saved'] == true)) 'saved': saved,
                };
                Navigator.pop(context, changes.isEmpty ? null : changes);
              },
              child: const Text('웹앱에 기록 저장'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('닫기'),
            ),
          ],
        ),
      ),
    );
  }
}
