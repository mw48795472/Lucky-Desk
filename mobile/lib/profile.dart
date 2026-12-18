import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'cloud.dart';
import 'comment_settings.dart';

/// Profile fields only travel over the authenticated profile endpoint.
class MemberProfile {
  final String name, phone;
  final int rev;
  const MemberProfile._(this.name, this.phone, this.rev);

  bool get isEmpty => name.isEmpty && phone.isEmpty;
  static final _letters = RegExp(r"^[\p{L}\p{M} .·'’-]+$", unicode: true);
  static final _letter = RegExp(r'\p{L}', unicode: true);

  factory MemberProfile.input(
    String displayName,
    String number, {
    int rev = 0,
  }) {
    final name = displayName.replaceAll(RegExp(r'^ +| +$'), '');
    if (name.isNotEmpty &&
        (name.runes.length > 40 ||
            !_letters.hasMatch(name) ||
            !_letter.hasMatch(name))) {
      throw const CloudError('이름은 숫자 없이 40자 이내로 입력하세요.');
    }
    final digits = number.replaceAll(RegExp(r'[ -]'), '');
    if (!RegExp(r'^[0-9 -]*$').hasMatch(number) ||
        number.trim().isNotEmpty &&
            !RegExp(r'^0[0-9]{8,10}$').hasMatch(digits)) {
      throw const CloudError('전화번호는 0으로 시작하는 국내 번호 9~11자리로 입력하세요.');
    }
    return MemberProfile._(name, digits, rev);
  }

  factory MemberProfile.response(Json data) {
    final name = data['name'], phone = data['phone'], rev = data['rev'];
    if (name is! String || phone is! String || rev is! int || rev < 0) {
      throw const CloudError('내 정보를 불러오지 못했습니다.');
    }
    return MemberProfile.input(name, phone, rev: rev);
  }
}

extension MemberProfileRequests on Cloud {
  Future<MemberProfile> loadProfile(Snapshot account) async =>
      MemberProfile.response(
        await send('profile', {'action': 'load'}, account.key),
      );

  Future<MemberProfile> saveProfile(
    Snapshot account,
    MemberProfile next,
  ) async {
    final saved = MemberProfile.response(
      await send('profile', {
        'action': 'save',
        'name': next.name,
        'phone': next.phone,
        'rev': next.rev,
      }, account.key),
    );
    // The service normalizes Unicode names to NFC.
    if (saved.rev != next.rev + 1 || saved.phone != next.phone) {
      throw const CloudError('저장 결과를 확인하지 못했습니다. 내 정보를 다시 불러오세요.');
    }
    return saved;
  }
}

String formatPhone(String digits, {bool mask = false}) {
  if (digits.length < 9 || digits.length > 11) return digits;
  final prefix = digits.startsWith('02') ? 2 : 3;
  final tail = digits.length - 4;
  final middle = mask ? '****' : digits.substring(prefix, tail);
  return '${digits.substring(0, prefix)}-$middle-${digits.substring(tail)}';
}

// Keep edits and invalid international prefixes intact for validation. Avoid
// rewriting the cursor when correcting a digit in the middle of a number.
final _phoneFormat = TextInputFormatter.withFunction((oldValue, newValue) {
  final value = newValue.text;
  if (newValue.selection.baseOffset != value.length ||
      !newValue.composing.isCollapsed ||
      !RegExp(r'^0[0-9 -]+$').hasMatch(value) ||
      value.length < oldValue.text.length)
    return newValue;
  final digits = value.replaceAll(RegExp(r'[ -]'), '');
  final formatted = formatPhone(digits);
  return TextEditingValue(
    text: formatted,
    selection: TextSelection.collapsed(offset: formatted.length),
  );
});

class ProfileFields extends StatelessWidget {
  final TextEditingController name, phone;
  final bool enabled;
  const ProfileFields({
    super.key,
    required this.name,
    required this.phone,
    required this.enabled,
  });

  @override
  Widget build(BuildContext context) => AutofillGroup(
    onDisposeAction: AutofillContextAction.cancel,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: name,
          enabled: enabled,
          keyboardType: TextInputType.name,
          autofillHints: const [AutofillHints.name],
          textInputAction: TextInputAction.next,
          enableIMEPersonalizedLearning: false,
          autocorrect: false,
          enableSuggestions: false,
          decoration: const InputDecoration(
            labelText: '이름',
            prefixIcon: Icon(Icons.badge_outlined),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: phone,
          enabled: enabled,
          keyboardType: TextInputType.phone,
          autofillHints: const [AutofillHints.telephoneNumberNational],
          inputFormatters: [_phoneFormat],
          enableIMEPersonalizedLearning: false,
          autocorrect: false,
          enableSuggestions: false,
          decoration: const InputDecoration(
            labelText: '전화번호',
            hintText: '010-1234-5678',
            prefixIcon: Icon(Icons.phone_outlined),
          ),
        ),
      ],
    ),
  );
}

class ProfilePage extends StatefulWidget {
  final Cloud cloud;
  final Snapshot account;
  final MemberProfile? retry;
  final VoidCallback onSaved;

  const ProfilePage({
    super.key,
    required this.cloud,
    required this.account,
    required this.onSaved,
    this.retry,
  });

  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> with WidgetsBindingObserver {
  final name = TextEditingController(), phone = TextEditingController();
  MemberProfile? saved;
  bool editing = false, conflict = false, busy = false;
  final revealed = <String>{};
  String? message, error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    load();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed && revealed.isNotEmpty) {
      setState(revealed.clear);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    name.dispose();
    phone.dispose();
    super.dispose();
  }

  Future<void> openCommentSettings() async {
    setState(revealed.clear);
    final expired = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            CommentSettings(cloud: widget.cloud, account: widget.account),
      ),
    );
    if (expired == true && mounted) Navigator.pop(context, true);
  }

  void closeEditor() {
    editing = false;
    revealed.clear();
    name.clear();
    phone.clear();
    error = null;
  }

  void edit() {
    // Never apply a pending signup to a newer profile from another device.
    final source = saved!.rev == 0 ? widget.retry ?? saved! : saved!;
    setState(() {
      revealed.clear();
      editing = true;
      message = null;
      name.text = source.name;
      phone.text = formatPhone(source.phone);
    });
  }

  Future<void> load() => request(false);
  Future<void> save() => request(true);

  Future<void> request(bool saving) async {
    if (busy || (saving && conflict)) return;
    if (saving) FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = null;
      message = null;
      revealed.clear();
    });
    try {
      final result = saving
          ? await widget.cloud.saveProfile(
              widget.account,
              MemberProfile.input(name.text, phone.text, rev: saved!.rev),
            )
          : await widget.cloud.loadProfile(widget.account);
      if (!mounted) return;
      saved = result;
      closeEditor();
      conflict = false;
      if (saving || result.rev > 0) widget.onSaved();
      if (saving) message = '내 정보를 저장했습니다.';
    } on CloudError catch (e) {
      if (!mounted) return;
      if (e.status == 401) {
        Navigator.pop(context, true);
        return;
      }
      if (saving && e.status == 409) conflict = true;
      error = conflict
          ? '다른 기기에서 내 정보가 바뀌었습니다. 최신 정보를 불러온 뒤 다시 수정해 주세요.'
          : e.status == 0
          ? e.message
          : '내 정보를 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.';
    } catch (_) {
      error = '연결 상태를 확인하고 다시 시도해 주세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> copy(String label, String value) async {
    if (value.isEmpty) return;
    try {
      await Clipboard.setData(ClipboardData(text: value));
      if (mounted) setState(() => message = '$label 복사 완료');
    } catch (_) {
      if (mounted) setState(() => error = '복사하지 못했습니다.');
    }
  }

  Widget row(String label, String value, String display, String masked) {
    final visible = revealed.contains(label);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: Theme.of(context).textTheme.labelMedium),
                const SizedBox(height: 4),
                Text(
                  value.isEmpty
                      ? '미등록'
                      : visible
                      ? display
                      : masked,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ],
            ),
          ),
          if (value.isNotEmpty) ...[
            IconButton(
              tooltip: '$label ${visible ? '숨기기' : '보기'}',
              icon: Icon(
                visible
                    ? Icons.visibility_off_outlined
                    : Icons.visibility_outlined,
              ),
              onPressed: busy
                  ? null
                  : () => setState(() {
                      if (!revealed.remove(label)) revealed.add(label);
                    }),
            ),
            IconButton(
              tooltip: '$label 복사',
              icon: const Icon(Icons.copy_outlined),
              onPressed: busy ? null : () => copy(label, value),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final profile = saved;
    final color = Theme.of(context).colorScheme;
    return PopScope(
      canPop: !busy,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('내 정보'),
          actions: [
            if (!editing)
              IconButton(
                tooltip: '내 정보 새로고침',
                icon: const Icon(Icons.refresh),
                onPressed: busy ? null : load,
              ),
          ],
        ),
        body: SafeArea(
          child: Align(
            alignment: Alignment.topCenter,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(20),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 520),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const SizedBox(height: 6),
                    Text(
                      '기본 정보',
                      style: Theme.of(context).textTheme.headlineSmall
                          ?.copyWith(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      '웹과 앱에서 함께 쓰는 선택 정보입니다. AI 초안이나 외부 설문에 자동으로 보내지 않습니다.',
                    ),
                    const SizedBox(height: 18),
                    if (busy) const LinearProgressIndicator(),
                    if (message != null || error != null)
                      Semantics(
                        liveRegion: true,
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          child: Text(
                            error ?? message!,
                            style: TextStyle(
                              color: error == null
                                  ? color.primary
                                  : color.error,
                            ),
                          ),
                        ),
                      ),
                    if (profile == null && !busy)
                      OutlinedButton(
                        onPressed: load,
                        child: const Text('다시 시도'),
                      ),
                    if (editing) ...[
                      ProfileFields(name: name, phone: phone, enabled: !busy),
                      const SizedBox(height: 12),
                      const Text('지울 항목은 비워 두고 저장하세요.'),
                      const SizedBox(height: 14),
                      if (conflict)
                        OutlinedButton(
                          onPressed: busy ? null : load,
                          child: const Text('최신 정보 불러오기'),
                        ),
                      FilledButton(
                        onPressed: busy || conflict ? null : save,
                        child: const Text('저장하기'),
                      ),
                      Wrap(
                        alignment: WrapAlignment.spaceBetween,
                        children: [
                          TextButton(
                            onPressed: busy
                                ? null
                                : () => setState(closeEditor),
                            child: const Text('취소'),
                          ),
                          TextButton(
                            onPressed: busy
                                ? null
                                : () {
                                    name.clear();
                                    phone.clear();
                                  },
                            child: const Text('모두 지우기'),
                          ),
                        ],
                      ),
                    ] else if (profile != null) ...[
                      Material(
                        color: color.surface,
                        borderRadius: BorderRadius.circular(20),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 6,
                          ),
                          child: Column(
                            children: [
                              row(
                                '이름',
                                profile.name,
                                profile.name,
                                profile.name.characters.length < 2
                                    ? '*'
                                    : '${profile.name.characters.first}**',
                              ),
                              const Divider(height: 1),
                              row(
                                '전화번호',
                                profile.phone,
                                formatPhone(profile.phone),
                                formatPhone(profile.phone, mask: true),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                      const Text('복사한 항목은 기기 클립보드에 남습니다. 필요한 칸에 직접 붙여 넣으세요.'),
                      const SizedBox(height: 18),
                      FilledButton.icon(
                        onPressed: busy
                            ? null
                            : conflict
                            ? load
                            : edit,
                        icon: const Icon(Icons.edit_outlined),
                        label: Text(
                          conflict
                              ? '최신 정보 불러오기'
                              : profile.isEmpty
                              ? '정보 입력'
                              : '정보 수정',
                        ),
                      ),
                    ],
                    if (!editing) ...[
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: busy ? null : openCommentSettings,
                        icon: const Icon(Icons.chat_bubble_outline),
                        label: const Text('댓글 설정'),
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
