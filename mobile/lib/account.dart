import 'package:flutter/material.dart';
import 'cloud.dart';

enum AccountOutcome { changed, recovered, expired, emailRequested }

enum _Action {
  issue('복구 코드', '복구 코드 발급'),
  change('비밀번호 변경', '비밀번호 변경'),
  recover('아이디', '비밀번호 재설정'),
  email('이메일', '복구 메일 받기');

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
  bool busy = false;
  String? issued;
  String? error;

  @override
  void dispose() {
    for (final controller in [id, secret, password, confirm]) {
      controller.dispose();
    }
    super.dispose();
  }

  void clearSecrets() {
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
        enabled: !busy,
        obscureText: controller != id,
        autocorrect: false,
        enableSuggestions: false,
        enableIMEPersonalizedLearning: false,
        keyboardType: email ? TextInputType.emailAddress : TextInputType.text,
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
                            : (value) => setState(() {
                                action = value.single;
                                error = null;
                                id.clear();
                                clearSecrets();
                              }),
                      ),
                      const SizedBox(height: 18),
                      Text(switch (action) {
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
                      if (action != _Action.email)
                        field(secret, signedIn ? '현재 비밀번호' : '복구 코드'),
                      if (action == _Action.recover ||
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
