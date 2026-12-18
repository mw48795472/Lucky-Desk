import 'package:flutter/material.dart';

import 'cloud.dart';
import 'survey.dart' show sensitive;

const commentTones = ['자연스럽게', '다정하게', '간결하게', '유쾌하게'];

final _handle = RegExp(r'^@?[a-zA-Z0-9_][a-zA-Z0-9_.]{0,29}$');
final _facebook = RegExp(
  r'^https://(?:(?:www|m)\.)?facebook\.com/(?:profile\.php\?id=[0-9]{1,30}|[a-zA-Z0-9][a-zA-Z0-9.]{0,99}/?)$',
);

String _username(String raw) {
  if (!_handle.hasMatch(raw) || raw.endsWith('.') || raw.contains('..')) {
    throw const CloudError('인스타그램 아이디는 영문, 숫자, 마침표, 밑줄로 30자 이내로 입력하세요.');
  }
  return raw.replaceFirst('@', '').toLowerCase();
}

/// Personal contact fields never enter the comment preferences request.
class CommentSettings extends StatefulWidget {
  final Cloud cloud;
  final Snapshot account;

  const CommentSettings({
    super.key,
    required this.cloud,
    required this.account,
  });

  @override
  State<CommentSettings> createState() => _CommentSettingsState();
}

class _CommentSettingsState extends State<CommentSettings> {
  final instagram = TextEditingController();
  final facebook = TextEditingController();
  final friends = TextEditingController();
  final interests = TextEditingController();

  int? rev;
  String tone = commentTones.first;
  bool emoji = false, busy = false, conflict = false, changed = false;
  String? error, notice;

  @override
  void initState() {
    super.initState();
    request();
  }

  @override
  void dispose() {
    for (final c in [instagram, facebook, friends, interests]) {
      c.dispose();
    }
    super.dispose();
  }

  Json preferences() {
    final profileLink = facebook.text.trim();
    if (profileLink.isNotEmpty &&
        (!_facebook.hasMatch(profileLink) ||
            profileLink.endsWith('.php') ||
            profileLink.endsWith('.php/'))) {
      throw const CloudError('페이스북 프로필 주소를 확인하세요. 게시물이나 공유 링크는 사용할 수 없습니다.');
    }
    final subjects = interests.text.trim();
    if (subjects.runes.length > 150 ||
        sensitive(subjects) ||
        subjects.contains('#')) {
      throw const CloudError('관심사는 개인정보, 링크, 태그를 제외하고 150자 이내로 입력하세요.');
    }
    final handles = <String>{};
    for (final part in friends.text.split(RegExp(r'[\s,]+'))) {
      if (part.isEmpty) continue;
      handles.add(_username(part));
    }
    if (handles.length > 10) throw const CloudError('친구는 최대 10명까지 저장할 수 있습니다.');
    final account = instagram.text.trim();
    return {
      'instagram': account.isEmpty ? '' : _username(account),
      'facebook': profileLink,
      'friends': handles.toList(),
      'interests': subjects,
      'tone': tone,
      'emoji': emoji,
    };
  }

  void apply(Json result, {required bool saving}) {
    final next = result['rev'], data = result['preferences'];
    if (next is! int ||
        next < 0 ||
        (saving && next != rev! + 1) ||
        data is! Json ||
        data['instagram'] is! String ||
        data['facebook'] is! String ||
        data['interests'] is! String ||
        !commentTones.contains(data['tone']) ||
        data['emoji'] is! bool ||
        data['friends'] is! List ||
        (data['friends'] as List).any((value) => value is! String)) {
      throw const CloudError('댓글 설정을 확인하지 못했습니다. 다시 시도해 주세요.');
    }
    rev = next;
    instagram.text = data['instagram'];
    facebook.text = data['facebook'];
    friends.text = (data['friends'] as List).map((s) => '@$s').join(', ');
    interests.text = data['interests'];
    tone = data['tone'];
    emoji = data['emoji'];
    changed = conflict = false;
    if (saving) notice = '댓글 설정을 저장했습니다.';
  }

  Future<void> request({bool saving = false}) async {
    if (busy || saving && (rev == null || conflict || !changed)) return;
    if (saving) FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      error = notice = null;
    });
    try {
      final result = await widget.cloud.send(
        'comment',
        saving
            ? {'action': 'savePrefs', 'rev': rev, 'preferences': preferences()}
            : {'action': 'prefs'},
        widget.account.key,
      );
      if (mounted) apply(result, saving: saving);
    } on CloudError catch (e) {
      if (!mounted) return;
      if (e.status == 401) {
        Navigator.pop(context, true);
        return;
      }
      if (e.status == 409) conflict = true;
      error = conflict
          ? '다른 기기에서 댓글 설정이 바뀌었습니다. 최신 설정을 불러오면 지금 수정한 내용이 사라집니다.'
          : e.status == 0 || e.status == 422
          ? e.message
          : '댓글 설정을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.';
    } catch (_) {
      error = '댓글 설정을 확인하지 못했습니다. 다시 시도해 주세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void edit([VoidCallback? change]) {
    setState(() {
      change?.call();
      changed = true;
      notice = null;
      if (!conflict) error = null;
    });
  }

  Widget field(
    TextEditingController controller,
    String label,
    String hint, {
    int lines = 1,
    int? limit,
    TextInputType? type,
  }) {
    return TextField(
      controller: controller,
      enabled: !busy,
      keyboardType: type,
      autocorrect: false,
      enableSuggestions: false,
      enableIMEPersonalizedLearning: false,
      maxLines: lines,
      maxLength: limit,
      onChanged: (_) => edit(),
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        alignLabelWithHint: true,
      ),
    );
  }

  Widget heading(String label, IconData icon) {
    final theme = Theme.of(context);
    return Row(
      children: [
        Icon(icon, color: theme.colorScheme.primary, size: 21),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            label,
            style: theme.textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.bold,
            ),
          ),
        ),
      ],
    );
  }

  Widget editor(ThemeData theme) => Expanded(
    child: SingleChildScrollView(
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (rev != null) ...[
            heading('댓글 스타일', Icons.tune),
            const SizedBox(height: 8),
            const Text(
              '댓글마다 바꿀 수 있습니다. 초안을 요청할 때 동의하면 말투, 관심사, 이모지 설정을 AI에 보냅니다.',
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 4,
              children: [
                for (final option in commentTones)
                  ChoiceChip(
                    label: Text(option),
                    selected: tone == option,
                    onSelected: busy ? null : (_) => edit(() => tone = option),
                  ),
              ],
            ),
            SwitchListTile.adaptive(
              value: emoji,
              onChanged: busy ? null : (v) => edit(() => emoji = v),
              title: const Text('이모지 사용'),
              contentPadding: EdgeInsets.zero,
            ),
            const SizedBox(height: 8),
            field(interests, '관심사', '예) 주말 산책, 전시, 여행', lines: 2, limit: 150),
            const Divider(height: 32),
            heading('소셜 계정과 친구', Icons.alternate_email),
            const SizedBox(height: 8),
            const Text('아이디와 친구 목록은 AI에 보내지 않습니다. 친구를 태그할 때는 먼저 허락을 받아 주세요.'),
            const SizedBox(height: 16),
            field(
              instagram,
              '인스타그램 아이디',
              '예) @bunny',
              type: TextInputType.text,
            ),
            const SizedBox(height: 14),
            field(friends, '자주 태그하는 친구', '예) @friend1, @friend2', lines: 2),
            const SizedBox(height: 6),
            Text(
              '인스타그램 아이디를 공백이나 쉼표로 구분해 최대 10명까지 입력하세요.',
              style: theme.textTheme.bodySmall,
            ),
            const SizedBox(height: 16),
            field(
              facebook,
              '페이스북 프로필 주소',
              'https://www.facebook.com/bunny',
              type: TextInputType.url,
            ),
            const SizedBox(height: 6),
            Text('페이스북 친구는 게시물에서 직접 선택하세요.', style: theme.textTheme.bodySmall),
          ],
        ],
      ),
    ),
  );

  Widget actions(ThemeData theme) => Padding(
    padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (error != null || notice != null)
          Semantics(
            liveRegion: true,
            child: Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                error ?? notice!,
                style: TextStyle(
                  color: error == null
                      ? theme.colorScheme.primary
                      : theme.colorScheme.error,
                ),
              ),
            ),
          ),
        if (conflict || rev == null)
          OutlinedButton(
            onPressed: busy ? null : () => request(),
            child: Text(conflict ? '최신 설정 불러오기' : '다시 시도'),
          )
        else
          FilledButton(
            onPressed: busy || !changed ? null : () => request(saving: true),
            child: const Text('설정 저장'),
          ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: !busy && !changed,
      onPopInvokedWithResult: (didPop, result) async {
        if (didPop || busy || !changed) return;
        final discard = await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            content: const Text('변경한 댓글 설정을 저장하지 않고 나갈까요?'),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('계속 수정'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('나가기'),
              ),
            ],
          ),
        );
        if (discard == true && context.mounted) Navigator.pop(context);
      },
      child: Scaffold(
        appBar: AppBar(title: const Text('댓글 설정')),
        body: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (busy) const LinearProgressIndicator(),
                  editor(theme),
                  actions(theme),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
