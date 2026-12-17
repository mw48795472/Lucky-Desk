import 'package:flutter/material.dart';
import 'cloud.dart';

enum AccountOutcome { changed, recovered, expired, emailRequested }

enum _Action {
  issue('복구 코드', '복구 코드 발급'),
  change('비밀번호 변경', '비밀번호 변경'),
  recover('아이디', '비밀번호 재설정'),
  email('이메일', '복구 메일 받기'),
  bind('복구 이메일 등록', '인증번호 받기'),
  verify('복구 이메일 등록', '인증번호 확인'),
  remove('복구 이메일 해제', '연결 해제'),
  request('아이디 계정 이메일 복구', '인증번호 받기'),
  reset('아이디 계정 이메일 복구', '비밀번호 재설정');

  const _Action(this.label, this.submit);
  final String label;
  final String submit;
}

class AccountPage extends StatefulWidget {
  const AccountPage({
    super.key,
    required this.cloud,
    this.account,
    this.loginId = '',
  });
  final Cloud cloud;
  final Snapshot? account;
  final String loginId;

  @override
  State<AccountPage> createState() => _AccountPageState();
}

class _AccountPageState extends State<AccountPage> {
  late final signedIn = widget.account != null;
  late final actions = signedIn
      ? [_Action.issue, _Action.change]
      : [_Action.recover, _Action.email];
  late _Action action = !signedIn && widget.loginId.contains('@')
      ? _Action.email
      : actions.first;
  late final id = TextEditingController(text: widget.loginId);
  final secret = TextEditingController();
  final password = TextEditingController();
  final confirm = TextEditingController();
  final address = TextEditingController();
  final otp = TextEditingController();
  bool mailEnabled = false;
  bool get mailMode => !actions.contains(action);
  bool busy = false;

  @override
  void initState() {
    super.initState();
    widget.cloud.hasRecoveryMail(widget.account).then((enabled) {
      if (enabled && mounted) setState(() => mailEnabled = true);
    });
  }

  void switchTo(_Action next) {
    setState(() {
      if (action == _Action.email || next == _Action.email) id.clear();
      action = next;
      error = null;
      address.clear();
      clearSecrets();
    });
  }

  String? issued;
  String? error;

  @override
  void dispose() {
    for (final controller in [id, secret, password, confirm, address, otp]) {
      controller.dispose();
    }
    super.dispose();
  }

  void clearSecrets() {
    otp.clear();
    secret.clear();
    password.clear();
    confirm.clear();
  }

  Future<void> submit() async {
    if (busy) return;
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = null;
    });
    try {
      final cloud = widget.cloud;
      switch (action) {
        case _Action.bind:
          await cloud.bindMail(widget.account!, secret.text, address.text);
          action = _Action.verify;
        case _Action.verify:
        case _Action.remove:
          final removing = action == _Action.remove;
          if (removing) {
            await cloud.removeMail(widget.account!, secret.text);
          } else {
            await cloud.bindMail(
              widget.account!,
              secret.text,
              address.text,
              otp: otp.text,
            );
          }
          if (!mounted) return;
          switchTo(actions.first);
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text(
                removing ? '복구 이메일 연결을 해제했습니다.' : '복구 이메일을 등록했습니다.',
              ),
            ),
          );
        case _Action.request:
          await cloud.requestOtp(id.text, address.text);
          action = _Action.reset;
        case _Action.reset:
          await cloud.recoverWithOtp(
            id.text,
            otp.text,
            password.text,
            confirm.text,
          );
          if (mounted) Navigator.pop(context, AccountOutcome.recovered);
        case _Action.issue:
          final value = await cloud.issueCode(widget.account!, secret.text);
          if (mounted) {
            clearSecrets();
            issued = value;
          }
          return;
        case _Action.change:
          await cloud.changePassword(
            widget.account!,
            secret.text,
            password.text,
            confirm.text,
          );
          if (mounted) Navigator.pop(context, AccountOutcome.changed);
        case _Action.recover:
          await cloud.recover(
            id.text,
            secret.text,
            password.text,
            confirm.text,
          );
          if (mounted) Navigator.pop(context, AccountOutcome.recovered);
        case _Action.email:
          await cloud.requestRecoveryEmail(id.text);
          if (mounted) Navigator.pop(context, AccountOutcome.emailRequested);
      }
    } on CloudError catch (e) {
      if (!mounted) return;
      if (signedIn && e.status == 401) {
        Navigator.pop(context, AccountOutcome.expired);
      } else {
        error = e.message;
      }
    } catch (_) {
      error = '요청을 처리하지 못했습니다. 다시 시도하세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget field(
    TextEditingController controller,
    String label, {
    bool email = false,
  }) {
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: TextField(
        key: ValueKey(label),
        controller: controller,
        enabled:
            !busy &&
            !((controller == id || controller == address) &&
                (action == _Action.reset || action == _Action.verify)),
        obscureText: controller != id && controller != address,
        autocorrect: false,
        enableSuggestions: false,
        enableIMEPersonalizedLearning: false,
        keyboardType: controller == otp
            ? TextInputType.number
            : email
            ? TextInputType.emailAddress
            : TextInputType.text,
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(labelText: label),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: !busy,
      child: Scaffold(
        appBar: AppBar(title: Text(signedIn ? '계정 설정' : '계정 복구')),
        body: SafeArea(
          child: Align(
            alignment: Alignment.topCenter,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(20),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 450),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (issued != null) ...[
                      const Text(
                        '복구 코드를 안전한 곳에 보관하세요. 이 화면을 닫으면 코드가 사라집니다. 다른 사람과 공유하지 마세요.',
                      ),
                      const SizedBox(height: 24),
                      SelectableText(
                        issued!,
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 24),
                      FilledButton(
                        onPressed: () => Navigator.pop(context),
                        child: const Text('보관했어요'),
                      ),
                    ] else ...[
                      if (mailMode)
                        Text(
                          action.label,
                          style: Theme.of(context).textTheme.titleLarge,
                        )
                      else
                        SegmentedButton<_Action>(
                          showSelectedIcon: false,
                          segments: [
                            for (final choice in actions)
                              ButtonSegment(
                                value: choice,
                                label: Text(choice.label),
                              ),
                          ],
                          selected: {action},
                          onSelectionChanged: busy
                              ? null
                              : (value) => switchTo(value.single),
                        ),
                      if (mailEnabled && !mailMode)
                        OutlinedButton.icon(
                          onPressed: busy
                              ? null
                              : () => switchTo(
                                  signedIn ? _Action.bind : _Action.request,
                                ),
                          icon: const Icon(Icons.mark_email_read_outlined),
                          label: Text(signedIn ? '복구 이메일 관리' : '아이디 계정 이메일 복구'),
                        ),
                      const SizedBox(height: 18),
                      Text(switch (action) {
                        _Action.bind =>
                          '현재 비밀번호와 사용할 이메일을 입력하세요. 비밀번호를 바꾸면 다시 등록해야 합니다.',
                        _Action.verify =>
                          '메일에 있는 8자리 인증번호를 입력하세요. 10분 안에 한 번만 사용할 수 있습니다.',
                        _Action.remove =>
                          '이메일 복구 기능을 해제하려면 현재 비밀번호를 입력하세요. 복구 코드는 계속 사용할 수 있습니다.',
                        _Action.request => '아이디와 미리 인증한 복구 이메일을 입력하세요.',
                        _Action.reset =>
                          '아이디와 이메일이 일치하는 경우에만 8자리 인증번호를 보냅니다. 10분 안에 한 번만 사용할 수 있습니다.',
                        _Action.issue =>
                          '비밀번호를 잊었을 때 사용할 코드를 미리 받아 두세요. 비밀번호를 바꾸면 새 코드가 필요합니다.',
                        _Action.change =>
                          '비밀번호를 바꾸면 다시 로그인해야 합니다. 변경 후 복구 코드도 새로 받아 두세요.',
                        _Action.recover =>
                          '계정 설정에서 미리 받은 복구 코드가 필요합니다. 복구 후 새 코드를 발급받으세요.',
                        _Action.email =>
                          '기존 소유자 이메일 계정 전용입니다. 메일의 링크에서 새 비밀번호를 설정한 뒤 앱에 로그인하세요.',
                      }),
                      if (!signedIn)
                        field(
                          id,
                          action == _Action.email ? '등록한 이메일' : '아이디',
                          email: action == _Action.email,
                        ),
                      if (mailEnabled &&
                          (action == _Action.reset ||
                              action == _Action.change ||
                              action == _Action.recover))
                        const Text('비밀번호를 바꾸면 복구 이메일도 다시 등록하세요.'),
                      if (mailMode && action != _Action.remove)
                        field(address, '복구 이메일', email: true),
                      if (signedIn || action == _Action.recover)
                        field(secret, signedIn ? '현재 비밀번호' : '복구 코드'),
                      if (action == _Action.verify || action == _Action.reset)
                        field(otp, '인증번호 8자리'),
                      if (action == _Action.recover ||
                          action == _Action.reset ||
                          action == _Action.change) ...[
                        field(password, '새 비밀번호 (8~256자)'),
                        field(confirm, '새 비밀번호 확인'),
                      ],
                      if (error != null)
                        Padding(
                          padding: const EdgeInsets.only(top: 12),
                          child: Text(
                            error!,
                            style: TextStyle(
                              color: Theme.of(context).colorScheme.error,
                            ),
                          ),
                        ),
                      const SizedBox(height: 18),
                      if (busy) const LinearProgressIndicator(),
                      FilledButton(
                        onPressed: busy ? null : submit,
                        child: Text(action.submit),
                      ),
                      if (mailEnabled) ...[
                        if (action == _Action.bind)
                          TextButton(
                            onPressed: busy
                                ? null
                                : () => switchTo(_Action.remove),
                            child: const Text('복구 이메일 해제'),
                          ),
                        if (action == _Action.verify || action == _Action.reset)
                          TextButton(
                            onPressed: busy
                                ? null
                                : () => switchTo(
                                    signedIn ? _Action.bind : _Action.request,
                                  ),
                            child: const Text('처음부터 다시 요청'),
                          ),
                        if (mailMode)
                          TextButton(
                            onPressed: busy
                                ? null
                                : () => switchTo(actions.first),
                            child: const Text('다른 방법 선택'),
                          ),
                      ],
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
