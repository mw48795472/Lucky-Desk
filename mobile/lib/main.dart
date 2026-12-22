import 'auto_entry_page.dart';
import 'result_check.dart';
import 'calendar.dart';
import 'dart:math';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'account.dart';
import 'comment_links.dart';
import 'comment_page.dart';
import 'event_analysis_page.dart';
import 'entry_links.dart';
import 'pc_monitor.dart';
import 'pc_status_page.dart';
import 'admin_page.dart';
import 'survey.dart';
import 'survey_page.dart';
import 'profile.dart';
import 'proof_links.dart';
import 'proof_page.dart';
import 'cloud.dart';
import 'design.dart';
import 'insights.dart';
import 'phone_store.dart';
import 'update_page.dart';

export 'design.dart' show pine, mint, ink;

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
  final PhoneStore store;
  const Desk({super.key, this.transport, this.store = const PhoneStore()});
  @override
  State<Desk> createState() => _DeskState();
}

class _DeskState extends State<Desk> with WidgetsBindingObserver {
  final session = Session();
  late final cloud = Cloud(widget.transport ?? session.send);
  final user = TextEditingController(),
      password = TextEditingController(),
      confirm = TextEditingController(),
      signupName = TextEditingController(),
      signupPhone = TextEditingController(),
      query = TextEditingController();
  Snapshot? snapshot;
  MemberProfile? pendingProfile;
  bool busy = false, stale = false;
  bool joining = false, showPassword = false;
  String error = '', filter = '전체';
  String platform = '';
  final channels = <Json, Set<String>>{};
  List<String> platforms = const [];
  int page = 0;
  DateTime? synced;
  final ask = TextEditingController();
  String asked = '', answerNote = '';
  List<Json> answers = const [];
  bool asking = false;

  /// "로그인 상태 유지": the session (never the password) stays on this phone.
  bool keepLogin = false, canKeep = false, restoring = false;

  /// Applicant counts typed on this phone, keyed by event id.
  Map<String, Json> counts = {};
  String countsFor = '';
  Predict predict = (_) => null;
  int period = 0;
  String sort = '확률순';
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    session.onCookies = (cookies) {
      if (keepLogin && snapshot != null && cookies.isNotEmpty) {
        widget.store.saveLogin(cookies);
      }
    };
    restoreLogin();
  }

  Future<void> restoreLogin() async {
    final store = widget.store;
    final can = await store.canKeepLogin();
    final keep = can && await store.keepLogin();
    final saved = keep ? await store.readLogin() : null;
    if (!mounted) return;
    setState(() {
      canKeep = can;
      keepLogin = keep;
    });
    if (saved == null || saved.isEmpty || snapshot != null || busy) return;
    setState(() => restoring = true);
    session.restore(saved);
    try {
      final value = await cloud.load();
      if (mounted && snapshot == null) {
        setState(() => accept(value));
        final fresh = session.cookies;
        if (fresh.isNotEmpty) await store.saveLogin(fresh);
      }
    } catch (e) {
      final expired = e is CloudError && e.status == 401;
      if (expired) await store.clearLogin();
      session.clear();
      if (mounted) {
        setState(
          () => error = expired
              ? '로그인 유지 기간이 끝났어요. 다시 로그인하세요.'
              : '저장된 로그인으로 연결하지 못했어요. 인터넷을 확인하고 다시 로그인하세요.',
        );
      }
    } finally {
      if (mounted) setState(() => restoring = false);
    }
  }

  void rememberLogin() {
    final store = widget.store;
    store.setKeepLogin(keepLogin);
    final cookies = session.cookies;
    if (keepLogin && cookies.isNotEmpty) {
      store.saveLogin(cookies);
    } else {
      store.clearLogin();
    }
  }

  void applyCounts(List<Json> events) {
    for (final e in events) {
      final saved = counts[e['id']];
      if (saved == null ||
          saved['end'] != e['end'] ||
          saved['listed'] != e['winners'] ||
          chance({...e, ...saved}) == null)
        continue;
      e['applicants'] = saved['applicants'];
      if (saved['drawWinners'] != null) e['drawWinners'] = saved['drawWinners'];
    }
  }

  Future<void> loadCounts(Snapshot base) async {
    final saved = await widget.store.counts(base.key);
    final data = snapshot;
    if (!mounted || data == null || data.key != base.key) return;
    setState(() {
      counts = saved;
      countsFor = base.key;
      applyCounts(data.events);
      predict = estimates(data.events, data.today);
    });
  }

  /// Applicant counts for one event, kept on this phone like the web keeps
  /// them in the browser.
  Future<void> editCounts(BuildContext from, Json e) async {
    final result = await askCounts(from, e);
    final data = snapshot;
    if (result == null || !mounted || data == null) return;
    if (countsFor != data.key) await loadCounts(data);
    if (!mounted || snapshot != data) return;
    final id = e['id'].toString();
    setState(() {
      e.remove('applicants');
      e.remove('drawWinners');
      if (result['clear'] == true) {
        counts.remove(id);
      } else {
        counts[id] = {...result, 'end': e['end'], 'listed': e['winners']};
        e.addAll(result);
      }
      predict = estimates(data.events, data.today);
    });
    await widget.store.saveCounts(data.key, counts);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    for (final c in [
      user,
      password,
      confirm,
      query,
      ask,
      signupName,
      signupPhone,
    ]) {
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
    pendingProfile = null;
    query.clear();
    ask.clear();
    asked = answerNote = '';
    answers = const [];
    asking = false;
    user.clear();
    clearPasswords();
    joining = false;
    page = 0;
    filter = '전체';
    platform = '';
    channels.clear();
    platforms = const [];
    synced = null;
    stale = false;
    counts = {};
    countsFor = '';
    predict = (_) => null;
    period = 0;
    sort = '확률순';
    widget.store.clearLogin();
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
      if (snapshot != null && e is CloudError && e.status == 401) {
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
    channels.clear();
    for (final e in value.events) {
      channels[e] = eventPlatforms(e);
      if (isCommentEvent(e)) channels[e]!.add('댓글형');
      if (isProofEvent(e)) channels[e]!.add('구독 인증');
    }
    final available = channels.values.expand((values) => values).toSet();
    platforms = [
      for (final name in ['구독 인증', '댓글형', '네이버폼', '구글폼'])
        if (available.remove(name)) name,
      ...(available.toList()..sort()),
    ];
    if (!platforms.contains(platform)) platform = '';
    stale = false;
    synced = DateTime.now();
    if (countsFor == value.key) {
      applyCounts(value.events);
    } else {
      loadCounts(value);
    }
    predict = estimates(value.events, value.today);
  }

  Future<void> refresh() => run(() async {
    accept(await cloud.load(snapshot));
  });
  void clearPasswords() {
    password.clear();
    confirm.clear();
    signupName.clear();
    signupPhone.clear();
    showPassword = false;
  }

  void switchMode() {
    if (busy) return;
    FocusScope.of(context).unfocus();
    setState(() {
      clearPasswords();
      joining = !joining;
      error = '';
    });
  }

  void authenticate() => run(() async {
    FocusScope.of(context).unfocus();
    session.clear();
    showPassword = false;
    try {
      final info = joining
          ? MemberProfile.input(signupName.text, signupPhone.text)
          : null;
      final value = joining
          ? await cloud.register(user.text, password.text, confirm.text)
          : await cloud.login(user.text, password.text);
      if (!mounted) return;
      clearPasswords();
      joining = false;
      accept(value);
      rememberLogin();
      if (info != null && !info.isEmpty) {
        try {
          await cloud.saveProfile(value, info);
        } catch (e) {
          if (!mounted || snapshot != value) return;
          if (e is CloudError && e.status == 401) {
            reset();
            error = '가입이 완료됐습니다. 다시 로그인한 뒤 내 정보를 입력하세요.';
            return;
          }
          // Keep the retry only in memory for this authenticated account.
          pendingProfile = info;
        }
      }
    } on RegisteredWithoutSession {
      if (mounted) {
        session.clear();
        clearPasswords();
        joining = false;
      }
      rethrow;
    } on CloudError catch (e) {
      session.clear();
      if (!joining && e.status == 401) {
        if (mounted) clearPasswords();
        throw const CloudError('아이디 또는 이메일과 비밀번호를 확인하세요.');
      }
      rethrow;
    }
  });
  void logout() => run(() async {
    try {
      await cloud.send('logout', {}, snapshot!.key);
    } finally {
      if (mounted) reset();
    }
  });

  /// Open the web app signed in as this account, or plainly if that fails.
  Future<void> openWeb() async {
    final base = snapshot;
    if (base == null || base.account.isEmpty) return browse(context, origin);
    String address = origin;
    try {
      address = await cloud.webHandoff(base);
    } on CloudError catch (e) {
      if (mounted && e.status != 404) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('자동 로그인 없이 웹을 열어요. ${e.message}')),
        );
      }
    }
    if (mounted) await browse(context, address);
  }

  Future<void> accountSettings() async {
    if (busy) return;
    if (snapshot?.account.isEmpty == true) {
      await browse(context, '$origin/#password');
      return;
    }
    clearPasswords();
    if (snapshot == null) session.clear();
    setState(() => error = '');
    final outcome = await Navigator.push<AccountOutcome>(
      context,
      MaterialPageRoute(
        builder: (_) => AccountPage(
          cloud: cloud,
          account: snapshot,
          loginId: user.text.trim(),
          open: browse,
        ),
      ),
    );
    if (!mounted || outcome == null) return;
    if (outcome == AccountOutcome.expired ||
        outcome == AccountOutcome.changed ||
        outcome == AccountOutcome.deleted) {
      setState(reset);
    }
    final message = switch (outcome) {
      AccountOutcome.expired => '세션이 만료됐습니다. 다시 로그인하세요.',
      AccountOutcome.recovered || AccountOutcome.changed => '새 비밀번호로 로그인하세요.',
      AccountOutcome.emailRequested => '등록된 소유자 이메일로만 복구 링크를 보냅니다. 메일함을 확인하세요.',
      AccountOutcome.deleted => '계정과 저장한 기록을 삭제했어요. 그동안 이용해 주셔서 고마워요.',
    };
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(message)));
  }

  Future<bool> showProfile(BuildContext from, Snapshot base) async {
    if (busy || snapshot != base) return false;
    FocusScope.of(from).unfocus();
    final expired = await Navigator.push<bool>(
      from,
      MaterialPageRoute(
        builder: (_) => ProfilePage(
          key: ValueKey(base.key),
          account: base,
          cloud: cloud,
          retry: pendingProfile,
          onSaved: () {
            if (mounted && snapshot == base && pendingProfile != null) {
              setState(() => pendingProfile = null);
            }
          },
        ),
      ),
    );
    return mounted && snapshot == base && expired == true;
  }

  Future<void> openProfile() async {
    if (await showProfile(context, snapshot!) && mounted) {
      setState(() {
        reset();
        error = '세션이 만료됐습니다. 다시 로그인하세요.';
      });
    }
  }

  Widget analysisPage(Snapshot base, Json event, SnapshotUpdate update) =>
      EventAnalysisPage(
        key: ValueKey((base.key, event['id'])),
        event: event,
        cloud: cloud,
        account: base,
        open: browse,
        onSnapshot: update,
      );

  Future<void> openAnalysis(
    Json event, {
    BuildContext? sheet,
    ValueChanged<Json>? onUpdate,
  }) => _openEventPage(
    sheet,
    (base, update) => analysisPage(base, event, (before, after) {
      final item = after.eventById(event['id']);
      if (item == null || !update(before, after)) return false;
      onUpdate?.call(item);
      return true;
    }),
  );

  Future<void> openPcStatus() => _openEventPage(
    null,
    (base, update) => PcStatusPage(
      account: base,
      cloud: cloud,
      onSnapshot: update,
      analysis: analysisPage,
    ),
  );

  Future<void> openAdmin() =>
      _openEventPage(null, (base, _) => AdminPage(account: base, cloud: cloud));

  Future<void> openSurvey(Json event, {BuildContext? sheet}) => _openEventPage(
    sheet,
    (base, _) => SurveyPage(
      key: ValueKey((base.key, event['id'])),
      event: event,
      request: (action, body) => cloud.survey(base, event['id'], action, body),
      open: browse,
      importSingleLink: sheet == null,
      profile: (from) => showProfile(from, base),
    ),
  );

  Future<void> _openEventPage(
    BuildContext? sheet,
    Widget Function(Snapshot, SnapshotUpdate) page,
  ) async {
    var base = snapshot!;
    bool update(Snapshot previous, Snapshot next) {
      if (!mounted ||
          previous != base ||
          snapshot != base ||
          busy ||
          next.key != previous.key ||
          (sheet != null && !sheet.mounted))
        return false;
      setState(() {
        base = next;
        accept(next);
      });
      return true;
    }

    FocusScope.of(sheet ?? context).unfocus();
    final screen = page(base, update);
    final expired = await Navigator.push<bool>(
      sheet ?? context,
      MaterialPageRoute(builder: (_) => screen),
    );
    if (expired != true || !mounted || snapshot != base) return;
    if (sheet != null && sheet.mounted) Navigator.pop(sheet);
    setState(() {
      reset();
      error = '세션이 만료됐습니다. 다시 로그인하세요.';
    });
  }

  /// Record won or lost for entered events whose announcement has passed.
  Future<void> openResults() async {
    final base = snapshot!;
    FocusScope.of(context).unfocus();
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ResultCheckPage(
          key: ValueKey(base.key),
          events: base.events,
          today: base.today,
          open: browse,
          onMark: (ids, state) async {
            // One change at a time, each against the latest version.
            var current = snapshot!;
            for (final id in ids) {
              await cloud.mark(current, id, {'state': state});
              current = await cloud.load(current);
              if (mounted) setState(() => accept(current));
            }
            return current.events;
          },
        ),
      ),
    );
  }

  /// The user picked this event. Personal details stay on the phone.
  Future<void> openAutoEntry(Json event, BuildContext sheet) async {
    final base = snapshot!;
    var entered = false;
    FocusScope.of(sheet).unfocus();
    await Navigator.push(
      sheet,
      MaterialPageRoute(
        builder: (_) => AutoEntryPage(
          key: ValueKey((base.key, event['id'])),
          event: event,
          open: browse,
          onEntered: () async {
            await cloud.mark(base, event['id'], {'state': 'entered'});
            entered = true;
          },
        ),
      ),
    );
    if (!entered || !mounted) return;
    // The sheet still shows the old state, so close it and reload.
    if (sheet.mounted) Navigator.pop(sheet);
    await run(() async => accept(await cloud.load(snapshot!)));
  }

  /// Records an entry the person confirmed, then reloads so the next mark
  /// uses the new version.
  Future<void> markEntered(Json event) async {
    final base = snapshot!;
    await cloud.mark(base, event['id'], {'state': 'entered'});
    final next = await cloud.load(base);
    if (mounted && snapshot?.key == base.key) setState(() => accept(next));
  }

  /// Saved comment events still to enter, the earliest deadline first.
  List<Json> commentQueue(Snapshot data) {
    final out = [
      for (final e in data.events)
        if (e['saved'] == true &&
            e['state'] == 'open' &&
            e['closed'] != true &&
            (channels[e]?.contains('댓글형') ?? false))
          e,
    ];
    String due(Json e) =>
        (e['end'] ?? '').toString().isEmpty ? '9999' : e['end'].toString();
    final order = {for (final (i, e) in out.indexed) e['id']: i};
    out.sort((a, b) {
      final byDue = due(a).compareTo(due(b));
      return byDue != 0 ? byDue : order[a['id']]!.compareTo(order[b['id']]!);
    });
    return out;
  }

  /// Opens each saved comment event in turn. The person likes and comments
  /// in Instagram; the app copies, opens and records.
  Future<void> runComments() async {
    if (busy || stale || snapshot == null) return;
    final ids = [for (final e in commentQueue(snapshot!)) e['id']];
    var done = 0;
    for (final (i, id) in ids.indexed) {
      final data = snapshot;
      if (!mounted || data == null) return;
      final event = data.eventById(id);
      if (event == null || event['state'] != 'open') continue;
      var entered = false;
      final outcome = await Navigator.push<CommentOutcome>(
        context,
        MaterialPageRoute(
          builder: (_) => CommentPage(
            key: ValueKey((data.key, id, 'run')),
            event: event,
            cloud: cloud,
            account: data,
            open: browse,
            step: (i + 1, ids.length),
            onEntered: () async {
              await markEntered(event);
              entered = true;
            },
          ),
        ),
      );
      if (!mounted) return;
      if (entered) done++;
      if (outcome == CommentOutcome.expired) {
        setState(() {
          reset();
          error = '세션이 만료됐습니다. 다시 로그인하세요.';
        });
        return;
      }
      if (outcome != CommentOutcome.next) break;
    }
    if (mounted && snapshot != null) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text('댓글 응모를 마쳤어요. 이번에 응모 완료 $done건')));
    }
  }

  Widget commentBanner(Snapshot data) {
    final count = commentQueue(data).length;
    if (count == 0) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Material(
        color: mint,
        borderRadius: BorderRadius.circular(18),
        child: InkWell(
          key: const Key('comment-run'),
          borderRadius: BorderRadius.circular(18),
          onTap: busy || stale ? null : runComments,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
            child: Row(
              children: [
                const CircleAvatar(
                  radius: 18,
                  backgroundColor: Colors.white,
                  child: Icon(Icons.chat_bubble_outline, color: pine, size: 19),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '댓글 응모 $count건 연속으로 하기',
                        style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          color: ink,
                        ),
                      ),
                      const Text(
                        '마감 빠른 순으로 하나씩 열어요',
                        style: TextStyle(fontSize: 12.5, color: muted),
                      ),
                    ],
                  ),
                ),
                const Text(
                  '시작',
                  style: TextStyle(color: pine, fontWeight: FontWeight.w800),
                ),
                const Icon(Icons.chevron_right, color: pine),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> openComments(Json event, {BuildContext? sheet}) async {
    final base = snapshot!;
    var entered = false;
    final outcome = await Navigator.push<CommentOutcome>(
      sheet ?? context,
      MaterialPageRoute(
        builder: (_) => CommentPage(
          key: ValueKey((base.key, event['id'])),
          event: event,
          cloud: cloud,
          account: base,
          open: browse,
          onEntered: () async {
            await markEntered(event);
            entered = true;
          },
        ),
      ),
    );
    if (!mounted || snapshot?.key != base.key) return;
    // The detail sheet still shows the old state, so close it.
    if (entered && sheet != null && sheet.mounted) Navigator.pop(sheet);
    if (outcome == CommentOutcome.expired) {
      if (sheet != null && sheet.mounted) Navigator.pop(sheet);
      setState(() {
        reset();
        error = '세션이 만료됐습니다. 다시 로그인하세요.';
      });
    } else if (outcome == CommentOutcome.mark && sheet == null) {
      await edit(event);
    }
  }

  Future<void> edit(Json e) async {
    final base = snapshot!;
    var item = e;
    final changes = await showModalBottomSheet<Json>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: const Color(0xfff5f8f6),
      builder: (context) => StatefulBuilder(
        builder: (context, redraw) => Editor(
          event: item,
          estimate: predict(item),
          onCounts: () async {
            await editCounts(context, item);
            if (context.mounted) redraw(() {});
          },
          onAnalysis: () => openAnalysis(
            item,
            sheet: context,
            onUpdate: (fresh) {
              if (context.mounted) redraw(() => item = fresh);
            },
          ),
          onSurvey: () => openSurvey(item, sheet: context),
          onComment: () => openComments(item, sheet: context),
          onAutoEntry: () => openAutoEntry(item, context),
        ),
      ),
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

  Widget updateButton({bool onDark = false}) => TextButton.icon(
    style: onDark
        ? TextButton.styleFrom(
            foregroundColor: Colors.white,
            padding: EdgeInsets.zero,
          )
        : null,
    onPressed: busy
        ? null
        : () {
            FocusScope.of(context).unfocus();
            Navigator.push<void>(
              context,
              MaterialPageRoute(builder: (_) => const UpdatePage()),
            );
          },
    icon: const Icon(Icons.system_update, size: 18),
    label: const Text('앱 업데이트'),
  );

  Widget signIn() => restoring
      ? Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Image.asset('assets/bunny.png', height: 80),
              const SizedBox(height: 16),
              const CircularProgressIndicator(),
              const SizedBox(height: 12),
              const Text('저장된 로그인 확인 중…', style: TextStyle(color: ink)),
            ],
          ),
        )
      : PopScope(
          canPop: !joining,
          onPopInvokedWithResult: (didPop, _) {
            if (!didPop && joining) switchMode();
          },
          child: Center(
            child: SingleChildScrollView(
              keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 400),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Image.asset('assets/bunny.png', height: joining ? 62 : 94),
                    const SizedBox(height: 8),
                    Text(
                      joining ? '회원가입' : 'Luck Bunny',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: pine,
                        fontSize: joining ? 27 : 34,
                        fontWeight: FontWeight.w900,
                        letterSpacing: -0.8,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      joining
                          ? '아이디나 이메일 중 하나로 가입하세요.'
                          : '웹과 앱에서 같은 계정으로 로그인하세요.',
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: ink),
                    ),
                    const SizedBox(height: 26),
                    TextField(
                      controller: user,
                      enabled: !busy,
                      autocorrect: false,
                      enableSuggestions: false,
                      keyboardType: TextInputType.emailAddress,
                      textInputAction: TextInputAction.next,
                      decoration: InputDecoration(
                        labelText: '아이디 또는 이메일',
                        prefixIcon: const Icon(Icons.person_outline),
                        helperText: joining ? '아이디는 영문·숫자로 시작하는 4~32자' : null,
                        helperMaxLines: 2,
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: password,
                      enabled: !busy,
                      autocorrect: false,
                      enableSuggestions: false,
                      enableIMEPersonalizedLearning: false,
                      obscureText: !showPassword,
                      textInputAction: joining
                          ? TextInputAction.next
                          : TextInputAction.done,
                      onSubmitted: joining ? null : (_) => authenticate(),
                      decoration: InputDecoration(
                        prefixIcon: const Icon(Icons.lock_outline),
                        labelText: '비밀번호',
                        hintText: joining ? '8자 이상' : null,
                        suffixIcon: IconButton(
                          tooltip: showPassword ? '비밀번호 숨기기' : '비밀번호 보기',
                          onPressed: busy
                              ? null
                              : () => setState(
                                  () => showPassword = !showPassword,
                                ),
                          icon: Icon(
                            showPassword
                                ? Icons.visibility_off_outlined
                                : Icons.visibility_outlined,
                          ),
                        ),
                      ),
                    ),
                    if (canKeep && !joining)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: CheckboxListTile(
                          key: const Key('keep-login'),
                          value: keepLogin,
                          onChanged: busy
                              ? null
                              : (v) => setState(() => keepLogin = v ?? false),
                          controlAffinity: ListTileControlAffinity.leading,
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          title: const Text(
                            '로그인 상태 유지',
                            style: TextStyle(
                              fontWeight: FontWeight.w700,
                              color: ink,
                              fontSize: 15,
                            ),
                          ),
                          subtitle: const Text(
                            '이 폰에만 암호화해 저장해요. 비밀번호는 저장하지 않아요. 공용 폰에서는 끄세요.',
                          ),
                        ),
                      ),
                    if (joining) ...[
                      const SizedBox(height: 12),
                      TextField(
                        controller: confirm,
                        enabled: !busy,
                        obscureText: !showPassword,
                        enableSuggestions: false,
                        autocorrect: false,
                        enableIMEPersonalizedLearning: false,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: '비밀번호 확인',
                          prefixIcon: Icon(Icons.lock_outline),
                        ),
                      ),
                      const SizedBox(height: 20),
                      const Text(
                        '내 정보 (선택)',
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          color: ink,
                        ),
                      ),
                      const SizedBox(height: 6),
                      const Text(
                        '입력하면 내 계정에 저장하고 웹과 앱에서 함께 씁니다. AI나 설문으로 자동 전송하지 않습니다. 나중에 바꾸거나 지울 수 있어요.',
                      ),
                      const SizedBox(height: 12),
                      ProfileFields(
                        name: signupName,
                        phone: signupPhone,
                        enabled: !busy,
                      ),
                    ],
                    if (error.isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 14),
                        child: Semantics(
                          liveRegion: true,
                          child: Text(
                            error,
                            style: TextStyle(
                              color: Theme.of(context).colorScheme.error,
                            ),
                          ),
                        ),
                      ),
                    const SizedBox(height: 20),
                    FilledButton(
                      onPressed: busy ? null : authenticate,
                      style: FilledButton.styleFrom(
                        minimumSize: const Size(0, 52),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(16),
                        ),
                      ),
                      child: Text(
                        joining ? '가입하기' : '로그인',
                        style: const TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: 16,
                        ),
                      ),
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      alignment: WrapAlignment.center,
                      spacing: 12,
                      children: [
                        if (!joining)
                          TextButton(
                            onPressed: busy ? null : accountSettings,
                            child: const Text(
                              '비밀번호 찾기',
                              style: TextStyle(color: ink),
                            ),
                          ),
                        TextButton(
                          onPressed: busy ? null : switchMode,
                          child: Text(
                            joining ? '로그인으로 돌아가기' : '회원가입',
                            style: const TextStyle(fontWeight: FontWeight.bold),
                          ),
                        ),
                      ],
                    ),
                    if (joining)
                      const Padding(
                        padding: EdgeInsets.symmetric(horizontal: 8),
                        child: Text(
                          '가입하면 개인정보처리방침에 따라 정보가 처리돼요. 만 14세 미만은 가입할 수 없어요.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: muted, fontSize: 13),
                        ),
                      ),
                    Center(
                      child: TextButton(
                        key: const Key('privacy'),
                        onPressed: () => browse(context, privacyUrl),
                        child: const Text(
                          '개인정보처리방침',
                          style: TextStyle(
                            color: muted,
                            decoration: TextDecoration.underline,
                          ),
                        ),
                      ),
                    ),
                    if (!joining) Center(child: updateButton()),
                  ],
                ),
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
              backgroundColor: Colors.white,
              surfaceTintColor: Colors.transparent,
              shape: const Border(bottom: BorderSide(color: Color(0xffe3ebe7))),
              titleSpacing: 16,
              title: Row(
                children: [
                  Image.asset('assets/bunny.png', height: 32),
                  const Flexible(
                    child: Text(
                      ' Luck Bunny',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontWeight: FontWeight.w900,
                        color: ink,
                        fontSize: 19,
                      ),
                    ),
                  ),
                ],
              ),
              actions: [
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 128),
                  child: TextButton(
                    key: const Key('account'),
                    style: TextButton.styleFrom(
                      backgroundColor: mint,
                      foregroundColor: pine,
                      shape: const StadiumBorder(),
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      minimumSize: const Size(0, 36),
                    ),
                    onPressed: () => showAccount(data),
                    child: Text(
                      data.displayName == '내 계정'
                          ? '내 계정'
                          : '${data.displayName}님',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                  ),
                ),
                IconButton(
                  onPressed: busy ? null : refresh,
                  tooltip: '새로고침',
                  icon: const Icon(Icons.refresh),
                ),
                IconButton(
                  onPressed: busy ? null : openWeb,
                  tooltip: '웹앱 열기 (자동 로그인)',
                  icon: const Icon(Icons.open_in_new),
                ),
                const SizedBox(width: 4),
              ],
            ),
      body: SafeArea(
        child: Column(
          children: [
            if (busy) const LinearProgressIndicator(),
            if (data != null && error.isNotEmpty)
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
              onDestinationSelected: openPage,
              backgroundColor: Colors.white,
              indicatorColor: mint,
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.space_dashboard_outlined),
                  selectedIcon: Icon(Icons.space_dashboard, color: pine),
                  label: '대시보드',
                ),
                NavigationDestination(
                  icon: Icon(Icons.bookmark_outline),
                  selectedIcon: Icon(Icons.bookmark, color: pine),
                  label: '내 이벤트',
                ),
                NavigationDestination(
                  icon: Icon(Icons.bar_chart_outlined),
                  selectedIcon: Icon(Icons.bar_chart, color: pine),
                  label: '당첨 분석',
                ),
                NavigationDestination(
                  icon: Icon(Icons.calendar_month_outlined),
                  label: '캘린더',
                ),
              ],
            ),
    );
  }

  /// Account summary and settings, opened from the "name님" button.
  void showAccount(Snapshot data) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (sheet) {
        // Close the sheet first so each action opens over the home screen.
        void Function()? close(void Function() action) => busy
            ? null
            : () {
                Navigator.pop(sheet);
                action();
              };
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: accountCard(data, close),
          ),
        );
      },
    );
  }

  Widget accountCard(
    Snapshot data,
    void Function()? Function(void Function()) close,
  ) {
    final events = data.events;
    final played = events.where((e) => e['state'] != 'open').length;
    final won = events.where((e) => e['state'] == 'won').length;
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: pine,
        borderRadius: BorderRadius.circular(24),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${data.displayName}   ·   ${TimeOfDay.fromDateTime(synced!).format(context)} 동기화',
            style: const TextStyle(color: mint),
          ),
          Wrap(
            spacing: 18,
            children: [
              TextButton.icon(
                style: TextButton.styleFrom(
                  foregroundColor: Colors.white,
                  padding: EdgeInsets.zero,
                ),
                icon: const Icon(Icons.person_outline),
                onPressed: close(openProfile),
                label: const Text('내 정보'),
              ),
              TextButton.icon(
                style: TextButton.styleFrom(
                  foregroundColor: Colors.white,
                  padding: EdgeInsets.zero,
                ),
                icon: const Icon(Icons.manage_accounts_outlined),
                onPressed: close(accountSettings),
                label: Text(data.account.isEmpty ? '웹에서 비밀번호 설정' : '계정 설정'),
              ),
              TextButton.icon(
                style: TextButton.styleFrom(
                  foregroundColor: Colors.white,
                  padding: EdgeInsets.zero,
                ),
                icon: const Icon(Icons.computer),
                onPressed: stale ? null : close(openPcStatus),
                label: const Text('PC 연결'),
              ),
              if (data.admin)
                TextButton.icon(
                  key: const Key('admin'),
                  style: TextButton.styleFrom(
                    foregroundColor: Colors.white,
                    padding: EdgeInsets.zero,
                  ),
                  icon: const Icon(Icons.admin_panel_settings_outlined),
                  onPressed: stale ? null : close(openAdmin),
                  label: const Text('관리자'),
                ),
              updateButton(onDark: true),
              TextButton.icon(
                style: TextButton.styleFrom(
                  foregroundColor: Colors.white,
                  padding: EdgeInsets.zero,
                ),
                icon: const Icon(Icons.logout),
                onPressed: close(logout),
                label: const Text('로그아웃'),
              ),
              TextButton.icon(
                style: TextButton.styleFrom(
                  foregroundColor: Colors.white,
                  padding: EdgeInsets.zero,
                ),
                icon: const Icon(Icons.privacy_tip_outlined),
                onPressed: () => browse(context, privacyUrl),
                label: const Text('개인정보처리방침'),
              ),
            ],
          ),
          if (pendingProfile != null)
            const Padding(
              padding: EdgeInsets.only(bottom: 12),
              child: Text(
                '가입은 완료됐지만 기본 정보를 저장하지 못했습니다. 내 정보에서 다시 저장하세요.',
                style: TextStyle(color: Colors.white),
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
    );
  }

  /// Home hero: the bunny picture and a question box, like the web home.
  Widget askHero(Snapshot data) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      TextField(
        controller: ask,
        maxLength: 300,
        textInputAction: TextInputAction.search,
        onSubmitted: (_) => askEvents(data),
        decoration: InputDecoration(
          counterText: '',
          prefixIcon: const Icon(Icons.auto_awesome, color: pine),
          hintText: 'AI에게 묻기 · 이번 주 마감 커피 쿠폰',
          suffixIcon: IconButton(
            tooltip: '질문하기',
            onPressed: asking ? null : () => askEvents(data),
            icon: const Icon(Icons.arrow_forward),
          ),
        ),
      ),
      if (asking) const LinearProgressIndicator(),
      if (asked.isNotEmpty && !asking) answerCard(),
      const SizedBox(height: 8),
    ],
  );

  Widget answerCard() => Card(
    color: mint,
    elevation: 0,
    margin: const EdgeInsets.only(top: 8),
    child: Padding(
      padding: const EdgeInsets.fromLTRB(16, 8, 8, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.auto_awesome, size: 18, color: pine),
              Expanded(
                child: Text(
                  ' 공지 검색 · $asked',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
              ),
              IconButton(
                tooltip: '검색 종료',
                onPressed: () => setState(() {
                  asked = '';
                  answers = const [];
                }),
                icon: const Icon(Icons.close),
              ),
            ],
          ),
          Text(answerNote),
          Wrap(
            spacing: 6,
            children: [
              for (final (i, e) in answers.indexed)
                ActionChip(
                  label: Text('[${i + 1}] ${e['host'] ?? e['title'] ?? ''}'),
                  onPressed: busy || stale ? null : () => edit(e),
                ),
            ],
          ),
        ],
      ),
    ),
  );

  Future<void> askEvents(Snapshot data) async {
    final text = ask.text.trim();
    if (text.isEmpty || asking) return;
    FocusScope.of(context).unfocus();
    setState(() => asking = true);
    List<Json> rows;
    try {
      final ids = await cloud.search(data, text);
      rows = [for (final id in ids) ?data.eventById(id)];
    } catch (_) {
      rows = matchEvents(data.events, text);
    }
    if (!mounted || snapshot != data) return;
    final top = rows.take(2).toList();
    setState(() {
      asking = false;
      asked = text;
      answers = top;
      answerNote = top.isEmpty
          ? '일치하는 이벤트가 없습니다. 경품명이나 참여 방식으로 다시 검색해 보세요.'
          : [
              for (final (i, e) in top.indexed)
                '[${i + 1}] ${e['host'] ?? ''} · ${e['title'] ?? ''}'
                    ' (${text.contains('발표') ? '발표 ${e['announcement'] ?? e['result'] ?? '미정'}' : '마감 ${e['end'] ?? '미정'}'})'
                    '${snippet(e)}',
            ].join('\n');
    });
  }

  void openPage(int i) => setState(() {
    page = i;
    filter = '전체';
    platform = '';
    query.clear();
  });

  void pick(String next) =>
      setState(() => filter = filter == next ? '전체' : next);

  Widget sortButton() => PopupMenuButton<String>(
    tooltip: '정렬',
    initialValue: sort,
    onSelected: (next) => setState(() => sort = next),
    itemBuilder: (_) => [
      for (final name in ['확률순', '마감순', '기본순'])
        PopupMenuItem(value: name, child: Text(name)),
    ],
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xffdbe5e0)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(
            sort,
            style: const TextStyle(fontWeight: FontWeight.w700, color: ink),
          ),
          const Icon(Icons.arrow_drop_down, size: 18, color: ink),
        ],
      ),
    ),
  );

  Widget pageHeader(Snapshot data) {
    final events = data.events;
    int count(bool Function(Json) test) => events.where(test).length;
    return switch (page) {
      0 => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          WinRateCard(
            summary: Summary.of(records(events, data.today, 0)),
            onTap: () => openPage(2),
          ),
          const SizedBox(height: 12),
          StatTiles(
            tiles: [
              StatTile(
                Icons.redeem_outlined,
                mint,
                pine,
                '진행 중',
                count((e) => e['closed'] != true),
                selected: filter == '진행 중',
                onTap: () => pick('진행 중'),
              ),
              StatTile(
                Icons.schedule,
                const Color(0xfffde8e6),
                alarm,
                '오늘 마감',
                count((e) => e['closed'] != true && e['days'] == 0),
                selected: filter == '오늘 마감',
                onTap: () => pick('오늘 마감'),
              ),
              StatTile(
                Icons.check_circle_outline,
                const Color(0xffe3ebff),
                const Color(0xff3456b8),
                '응모 완료',
                count((e) => e['state'] == 'entered'),
                selected: filter == 'entered',
                onTap: () => pick('entered'),
              ),
              StatTile(
                Icons.emoji_events_outlined,
                const Color(0xfffff1cc),
                const Color(0xff8a5a00),
                '당첨',
                count((e) => e['state'] == 'won'),
                selected: filter == 'won',
                onTap: () => pick('won'),
              ),
            ],
          ),
          commentBanner(data),
          const SizedBox(height: 16),
          askHero(data),
        ],
      ),
      1 => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            '내 이벤트',
            style: TextStyle(
              fontSize: 22,
              fontWeight: FontWeight.w900,
              color: ink,
            ),
          ),
          const Text(
            '저장하거나 응모한 이벤트예요',
            style: TextStyle(fontSize: 13, color: muted),
          ),
          commentBanner(data),
        ],
      ),
      _ => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AnalysisPanel(
            events: events,
            today: data.today,
            period: period,
            onPeriod: (next) => setState(() => period = next),
            types: (rows) => MethodStats(events: rows),
          ),
          const Text(
            '응모 기록',
            style: TextStyle(
              fontSize: 18,
              fontWeight: FontWeight.w900,
              color: ink,
            ),
          ),
        ],
      ),
    };
  }

  Widget dashboard(Snapshot data) {
    final events = data.events;
    if (page == 3)
      return RefreshIndicator(
        onRefresh: refresh,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          children: [
            EventCalendar(
              events: events,
              onOpen: (e) {
                if (!busy && !stale) edit(e);
              },
            ),
          ],
        ),
      );
    final term = query.text.trim().toLowerCase();
    final items = events.where((e) {
      if (page == 1 && e['saved'] != true && e['state'] == 'open' ||
          page == 2 && e['state'] == 'open')
        return false;
      if (platform.isNotEmpty && !channels[e]!.contains(platform)) return false;
      if (filter == '진행 중' && e['closed'] == true) return false;
      if (filter == '오늘 마감' && (e['closed'] == true || e['days'] != 0))
        return false;
      if (filter == '저장' && e['saved'] != true) return false;
      if (states.containsKey(filter) && e['state'] != filter) return false;
      return term.isEmpty ||
          channels[e]!.any((channel) => channel.toLowerCase().contains(term)) ||
          [
            'title',
            'host',
            'prize',
          ].any((k) => (e[k] ?? '').toString().toLowerCase().contains(term));
    }).toList();
    final chances = Map<Json, Estimate?>.identity();
    final order = Map<Json, int>.identity();
    for (final (i, e) in items.indexed) {
      chances[e] = predict(e);
      order[e] = i;
    }
    int keep(Json a, Json b) => order[a]!.compareTo(order[b]!);
    if (sort == '확률순') {
      items.sort((a, b) {
        final pa = chances[a]?.probability, pb = chances[b]?.probability;
        if (pa == pb) return keep(a, b);
        if (pa == null) return 1;
        if (pb == null) return -1;
        return pb.compareTo(pa);
      });
    } else if (sort == '마감순') {
      items.sort((a, b) {
        String due(Json e) => e['closed'] == true || (e['end'] ?? '') == ''
            ? '9999'
            : e['end'].toString();
        final byDue = due(a).compareTo(due(b));
        return byDue != 0 ? byDue : keep(a, b);
      });
    }
    final heading = page == 0
        ? sort == '확률순'
              ? '당첨 확률 높은 순'
              : sort == '마감순'
              ? '마감 임박 순'
              : '이벤트'
        : null;
    return RefreshIndicator(
      onRefresh: refresh,
      child: ListView.builder(
        // Each tab keeps its own scroll position.
        key: PageStorageKey<int>(page),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
        itemCount: items.length + 1,
        itemBuilder: (context, i) {
          if (i == 0)
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                pageHeader(data),
                if (dueResults(events, data.today) case final due
                    when due.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Card(
                    color: const Color(0xFFFFF8E1),
                    child: ListTile(
                      leading: const Icon(
                        Icons.emoji_events_outlined,
                        color: Color(0xFF7A5300),
                      ),
                      title: Text('발표가 지난 응모 ${due.length}건'),
                      subtitle: const Text('당첨 여부 기록하기'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: busy || stale ? null : openResults,
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                TextField(
                  controller: query,
                  onChanged: (_) => setState(() {}),
                  decoration: const InputDecoration(
                    prefixIcon: Icon(Icons.search),
                    hintText: '이벤트, 주최사, 경품 검색',
                  ),
                ),
                const SizedBox(height: 4),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: [
                      if (platforms.isNotEmpty)
                        Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: PopupMenuButton<String>(
                            tooltip: '플랫폼 선택',
                            initialValue: platform,
                            onSelected: (next) =>
                                setState(() => platform = next),
                            itemBuilder: (_) => [
                              for (final name in ['', ...platforms])
                                PopupMenuItem(
                                  value: name,
                                  child: Text(name.isEmpty ? '모든 플랫폼' : name),
                                ),
                            ],
                            child: Chip(
                              label: Text(platform.isEmpty ? '플랫폼' : platform),
                              avatar: const Icon(Icons.tune, size: 17),
                              backgroundColor: platform.isEmpty
                                  ? Colors.white
                                  : mint,
                              labelStyle: const TextStyle(
                                color: pine,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        ),
                      for (final k in [
                        '전체',
                        if (page == 0) ...['진행 중', '오늘 마감', 'open'],
                        if (page == 1) ...['저장', '진행 중'],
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
                  padding: const EdgeInsets.symmetric(vertical: 10),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text.rich(
                          TextSpan(
                            children: [
                              if (heading != null)
                                TextSpan(
                                  text: '$heading  ',
                                  style: const TextStyle(
                                    fontSize: 17,
                                    fontWeight: FontWeight.w900,
                                  ),
                                ),
                              TextSpan(
                                text: items.isEmpty
                                    ? '해당하는 이벤트가 없습니다.'
                                    : '${items.length}개 이벤트',
                                style: TextStyle(
                                  fontSize: heading == null ? 14 : 13,
                                  fontWeight: heading == null
                                      ? FontWeight.bold
                                      : FontWeight.w500,
                                  color: heading == null ? ink : muted,
                                ),
                              ),
                            ],
                          ),
                          style: const TextStyle(color: ink),
                        ),
                      ),
                      sortButton(),
                    ],
                  ),
                ),
              ],
            );
          final e = items[i - 1];
          // AI drafts and proof capture appear only for saved events.
          final saved = e['saved'] == true;
          final hasSurvey = saved && formLinks(e).isNotEmpty;
          final hasComments = saved && channels[e]!.contains('댓글형');
          final hasProof = saved && channels[e]!.contains('구독 인증');
          final off = busy || stale;
          return EventCard(
            event: e,
            estimate: chances[e],
            onTap: off ? null : () => edit(e),
            actions: [
              TextButton.icon(
                style: TextButton.styleFrom(padding: EdgeInsets.zero),
                onPressed: off ? null : () => openAnalysis(e),
                icon: const Icon(Icons.auto_awesome, size: 18),
                label: const Text('AI 분석'),
              ),
              if (hasProof)
                TextButton.icon(
                  style: TextButton.styleFrom(padding: EdgeInsets.zero),
                  onPressed: off
                      ? null
                      : () => ProofPage.show(context, e, browse),
                  icon: const Icon(Icons.screenshot_outlined, size: 18),
                  label: const Text('인증 캡처'),
                ),
              if (hasComments)
                IconButton.filledTonal(
                  tooltip: '댓글 초안 열기',
                  onPressed: off ? null : () => openComments(e),
                  icon: const Icon(Icons.chat_bubble_outline_rounded),
                ),
              if (hasSurvey)
                IconButton.filledTonal(
                  tooltip: '설문 초안 열기',
                  onPressed: off ? null : () => openSurvey(e),
                  icon: const Icon(Icons.edit_note_rounded),
                ),
            ],
          );
        },
      ),
    );
  }
}

class Editor extends StatefulWidget {
  final Json event;
  final VoidCallback onAnalysis, onSurvey, onComment;
  final VoidCallback? onAutoEntry, onCounts;
  final Estimate? estimate;
  const Editor({
    super.key,
    required this.event,
    required this.onAnalysis,
    required this.onSurvey,
    required this.onComment,
    this.onAutoEntry,
    this.onCounts,
    this.estimate,
  });
  @override
  State<Editor> createState() => _EditorState();
}

class _EditorState extends State<Editor> {
  // Keep the original optimistic-edit baseline across PC link updates.
  late final original = widget.event;
  Json get e => widget.event;
  late final memo = TextEditingController(text: original['memo'] ?? '');
  late String state = original['state'];
  late bool saved = original['saved'] == true;
  @override
  void dispose() {
    memo.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final direct = eventDirectLink(e);
    final address = direct ?? eventSourceLink(e);
    final title = (e['title'] ?? '').toString();
    final prize = (e['prize'] ?? '').toString().trim();
    final sub = [
      e['host'],
      e['source'],
    ].whereType<String>().where((s) => s.trim().isNotEmpty).join(' · ');
    final method = (e['method'] ?? '').toString();
    final platform = (e['platform'] ?? '').toString();
    final due = dueOf(e);
    final estimate = widget.estimate;
    final notice = [
      for (final k in ['steps', 'details'])
        if ((e[k] ?? '').toString().trim().isNotEmpty) e[k].toString().trim(),
    ];
    void save() {
      final changes = <String, dynamic>{
        if (state != original['state']) 'state': state,
        if (memo.text != (original['memo'] ?? '')) 'memo': memo.text,
        if (saved != (original['saved'] == true)) 'saved': saved,
      };
      Navigator.pop(context, changes.isEmpty ? null : changes);
    }

    const box = BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.all(Radius.circular(20)),
    );
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 4, 4, 0),
            child: Row(
              children: [
                IconButton(
                  tooltip: '뒤로',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.arrow_back),
                ),
                const Expanded(
                  child: Text(
                    '이벤트 상세',
                    style: TextStyle(
                      fontSize: 17,
                      fontWeight: FontWeight.w800,
                      color: ink,
                    ),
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
          ),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: 10,
                children: [
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: box,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Container(
                              width: 48,
                              height: 48,
                              decoration: BoxDecoration(
                                color: const Color(0xfffff1dc),
                                borderRadius: BorderRadius.circular(14),
                              ),
                              child: const Icon(
                                Icons.card_giftcard_outlined,
                                color: Color(0xffb26a00),
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  SelectableText(
                                    prize.isEmpty ? title : prize,
                                    style: const TextStyle(
                                      fontSize: 18,
                                      fontWeight: FontWeight.w900,
                                      color: ink,
                                      height: 1.3,
                                    ),
                                  ),
                                  if (prize.isNotEmpty && title.isNotEmpty)
                                    SelectableText(
                                      title,
                                      style: const TextStyle(
                                        fontSize: 13,
                                        color: muted,
                                      ),
                                    ),
                                  if (sub.isNotEmpty)
                                    Text(
                                      sub,
                                      style: const TextStyle(
                                        fontSize: 13,
                                        color: muted,
                                      ),
                                    ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 6,
                          runSpacing: 4,
                          children: [
                            if (method.isNotEmpty) Tag(method),
                            if (platform.isNotEmpty && platform != method)
                              Tag(platform),
                            if (due != null)
                              Tag(
                                due.$1,
                                color: due.$2 ? alarm : muted,
                                background: due.$2
                                    ? const Color(0xfffde8e6)
                                    : const Color(0xffeef3f0),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  if (estimate != null)
                    EstimateCard(
                      event: e,
                      estimate: estimate,
                      onCounts: widget.onCounts,
                    ),
                  InfoGrid(event: e),
                  FilledButton.icon(
                    onPressed: widget.onAnalysis,
                    icon: const Icon(Icons.auto_awesome),
                    label: const Text('AI 에이전트 분석'),
                  ),
                  if (widget.onAutoEntry != null &&
                      e['closed'] != true &&
                      original['state'] == 'open')
                    FilledButton.tonalIcon(
                      onPressed: widget.onAutoEntry,
                      icon: const Icon(Icons.assignment_turned_in_outlined),
                      label: const Text('자동 응모 · 구글폼/네이버폼'),
                    ),
                  if (e['saved'] == true) ...[
                    FilledButton.tonalIcon(
                      onPressed: widget.onSurvey,
                      icon: const Icon(Icons.edit_note),
                      label: const Text('설문 답변 · AI 초안'),
                    ),
                    OutlinedButton.icon(
                      onPressed: widget.onComment,
                      icon: const Icon(Icons.chat_bubble_outline_rounded),
                      label: const Text('댓글 응모 · AI 초안'),
                    ),
                    if (isProofEvent(e))
                      FilledButton.icon(
                        onPressed: () => ProofPage.show(context, e, browse),
                        icon: const Icon(Icons.screenshot_outlined),
                        label: const Text('구독 인증 캡처'),
                      )
                    else
                      OutlinedButton.icon(
                        onPressed: () => ProofPage.show(context, e, browse),
                        icon: const Icon(Icons.screenshot_outlined),
                        label: const Text('구독 인증 캡처'),
                      ),
                  ] else
                    const Text(
                      '저장한 이벤트에서 AI 초안과 인증 캡처를 사용할 수 있어요.',
                      style: TextStyle(color: Colors.black54),
                    ),
                  if (notice.isNotEmpty || (e['host'] ?? '') != '')
                    Container(
                      padding: const EdgeInsets.all(16),
                      decoration: box,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        spacing: 8,
                        children: [
                          const Text(
                            '공지 내용',
                            style: TextStyle(
                              fontWeight: FontWeight.w800,
                              color: ink,
                            ),
                          ),
                          for (final k in ['host', 'prize', 'steps', 'details'])
                            if ((e[k] ?? '').toString().isNotEmpty)
                              SelectableText(e[k].toString()),
                        ],
                      ),
                    ),
                  if (address != null)
                    OutlinedButton.icon(
                      onPressed: () => browse(context, address),
                      label: Text(
                        '${direct == null ? '출처 원문' : '최종 응모 링크'} · ${Uri.parse(address).host}',
                      ),
                      icon: const Icon(Icons.open_in_new),
                    ),
                  const Padding(
                    padding: EdgeInsets.only(top: 6),
                    child: Text(
                      '내 응모 기록',
                      style: TextStyle(fontWeight: FontWeight.w800, color: ink),
                    ),
                  ),
                  Wrap(
                    spacing: 6,
                    children: [
                      for (final k in states.keys)
                        ChoiceChip(
                          label: Text(states[k]!),
                          selected: state == k,
                          selectedColor: mint,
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
                  TextButton(
                    onPressed: () => Navigator.pop(context),
                    child: const Text('닫기'),
                  ),
                ],
              ),
            ),
          ),
          SafeArea(
            top: false,
            child: Container(
              padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
              decoration: const BoxDecoration(
                color: Colors.white,
                border: Border(top: BorderSide(color: Color(0xffe3ebe7))),
              ),
              child: Row(
                children: [
                  if (address != null) ...[
                    Expanded(
                      child: FilledButton.tonalIcon(
                        style: FilledButton.styleFrom(
                          minimumSize: const Size(0, 50),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14),
                          ),
                        ),
                        onPressed: () => browse(context, address),
                        icon: const Icon(Icons.north_east, size: 18),
                        label: Text(direct == null ? '원문 보기' : '응모하기'),
                      ),
                    ),
                    const SizedBox(width: 8),
                  ],
                  Expanded(
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        minimumSize: const Size(0, 50),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                      onPressed: save,
                      child: const Text(
                        '웹앱에 기록 저장',
                        style: TextStyle(fontWeight: FontWeight.w800),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// A short line of the steps or method, like the web's answer preview.
String snippet(Json e) {
  final text = (e['steps'] ?? e['method'] ?? '').toString().trim();
  if (text.isEmpty) return '';
  return ' — ${text.length > 125 ? '${text.substring(0, 125)}…' : text}';
}

/// Offline fallback for the home question: rank events by matching words.
List<Json> matchEvents(List<Json> events, String question) {
  final words = question
      .toLowerCase()
      .split(RegExp(r'[\s,.!?]+'))
      .map(
        (w) => w.replaceAll(RegExp(r'(이벤트|찾아줘|하는|가능한|에서|으로|은|는|이|가|을|를)$'), ''),
      )
      .where((w) => w.length > 1)
      .toList();
  final today = question.contains('오늘');
  final scored = <(int, Json)>[];
  for (final e in events) {
    if (e['closed'] == true) continue;
    final text = [
      'title',
      'host',
      'prize',
      'steps',
      'method',
    ].map((k) => (e[k] ?? '').toString().toLowerCase()).join(' ');
    var score = words.where(text.contains).length;
    if (today && e['days'] == 0) score += 2;
    if (score > 0) scored.add((score, e));
  }
  scored.sort((a, b) => b.$1.compareTo(a.$1));
  return [for (final (_, e) in scored) e];
}

/// Win rate by entry type: wins over decided results (won + lost).
class MethodStats extends StatelessWidget {
  final List<Json> events;
  const MethodStats({super.key, required this.events});

  static List<(String, int, int, int)> rows(List<Json> events) {
    final stats = <String, List<int>>{};
    for (final e in events) {
      final state = e['state'];
      if (state == 'open') continue;
      final method = (e['method'] ?? '').toString().trim();
      final s = stats.putIfAbsent(
        method.isEmpty ? '기타' : method,
        () => [0, 0, 0],
      );
      s[0]++;
      if (state == 'won') s[1]++;
      if (state == 'lost') s[2]++;
    }
    final out = [
      for (final MapEntry(:key, :value) in stats.entries)
        (key, value[0], value[1], value[2]),
    ];
    out.sort((a, b) => b.$2.compareTo(a.$2));
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final list = rows(events);
    if (list.isEmpty) return const SizedBox.shrink();
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              '유형별 당첨률',
              style: TextStyle(fontWeight: FontWeight.bold, color: ink),
            ),
            const Text(
              '당첨 ÷ (당첨 + 미당첨). 결과 대기는 제외해요.',
              style: TextStyle(fontSize: 12, color: Colors.black54),
            ),
            const SizedBox(height: 8),
            Center(
              child: SizedBox(
                width: 260,
                height: 230,
                child: CustomPaint(
                  painter: RadarPainter(
                    {
                      for (final type in radarTypes)
                        type:
                            list.where((r) => r.$1 == type).firstOrNull?.$2 ??
                            0,
                    },
                    labelStyle: DefaultTextStyle.of(
                      context,
                    ).style.copyWith(fontSize: 12, color: ink),
                  ),
                ),
              ),
            ),
            const SizedBox(height: 8),
            for (final (method, entered, won, lost) in list)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(
                  children: [
                    SizedBox(width: 72, child: Text(method)),
                    Expanded(
                      child: LinearProgressIndicator(
                        value: won + lost == 0 ? 0 : won / (won + lost),
                        color: pine,
                        backgroundColor: mint,
                        minHeight: 8,
                        borderRadius: BorderRadius.circular(4),
                      ),
                    ),
                    SizedBox(
                      width: 128,
                      child: Text(
                        won + lost == 0
                            ? ' 결과 대기 · 응모 $entered'
                            : ' ${(won * 100 / (won + lost)).round()}% · $won/${won + lost} · 응모 $entered',
                        textAlign: TextAlign.end,
                        style: const TextStyle(fontSize: 12),
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// The six entry types drawn on the radar. Others stay in the list only.
const radarTypes = ['설문', '퀴즈', '댓글', '팔로우', '인증', '간편응모'];

/// A hexagon radar of how many entries each type has, scaled to the largest.
class RadarPainter extends CustomPainter {
  final Map<String, int> counts;
  final TextStyle labelStyle;
  RadarPainter(
    this.counts, {
    this.labelStyle = const TextStyle(fontSize: 12, color: ink),
  });

  static Offset corner(Offset c, double r, int i, int n) {
    final a = -pi / 2 + 2 * pi * i / n;
    return c + Offset(cos(a), sin(a)) * r;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final n = radarTypes.length;
    final c = size.center(Offset.zero);
    final r = min(size.width, size.height) / 2 - 30;
    final grid = Paint()
      ..style = PaintingStyle.stroke
      ..color = const Color(0xffb8c9c0)
      ..strokeWidth = 1;
    for (var ring = 1; ring <= 4; ring++) {
      canvas.drawPath(
        Path()..addPolygon([
          for (var i = 0; i < n; i++) corner(c, r * ring / 4, i, n),
        ], true),
        grid,
      );
    }
    for (var i = 0; i < n; i++) {
      canvas.drawLine(c, corner(c, r, i, n), grid);
    }
    final most = counts.values.fold(0, max);
    final shape = Path()
      ..addPolygon([
        for (var i = 0; i < n; i++)
          corner(c, most == 0 ? 0 : r * counts[radarTypes[i]]! / most, i, n),
      ], true);
    canvas.drawPath(shape, Paint()..color = mint.withValues(alpha: 0.9));
    canvas.drawPath(
      shape,
      Paint()
        ..style = PaintingStyle.stroke
        ..color = pine
        ..strokeWidth = 2,
    );
    for (var i = 0; i < n; i++) {
      final label = TextPainter(
        text: TextSpan(
          text: '${radarTypes[i]} ${counts[radarTypes[i]]}',
          style: labelStyle,
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      final at = corner(c, r + 16, i, n);
      label.paint(canvas, at - Offset(label.width / 2, label.height / 2));
    }
  }

  @override
  bool shouldRepaint(RadarPainter old) =>
      old.counts.toString() != counts.toString();
}
