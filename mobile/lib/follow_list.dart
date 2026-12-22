import 'package:flutter/material.dart';

/// An account the event asks people to follow, opened as a profile link.
class FollowTarget {
  const FollowTarget(this.platform, this.id);

  /// 'instagram' or 'facebook'.
  final String platform;

  /// Lower-case username or page name, without "@".
  final String id;

  /// What the phone remembers once the person says they follow it.
  String get key => '$platform:$id';
  String get label => '@$id';
  String get site => platform == 'facebook' ? '페이스북' : '인스타그램';
  String get url => platform == 'facebook'
      ? 'https://www.facebook.com/$id'
      : 'https://www.instagram.com/$id/';

  @override
  bool operator ==(Object other) => other is FollowTarget && other.key == key;

  @override
  int get hashCode => key.hashCode;
}

final _followWords = RegExp(
  r'팔로우|팔로잉|팔로|맞팔|친추|구독|follow',
  caseSensitive: false,
);
final _tagWords = RegExp(r'친구|태그|소환|멘션|\btag', caseSensitive: false);
final _mention = RegExp(
  r'(?<![A-Za-z0-9_.@/])@([A-Za-z0-9_][A-Za-z0-9_.]{0,29})',
);
final _instagramLink = RegExp(
  r'instagram\.com/([A-Za-z0-9_][A-Za-z0-9_.]{0,29})(?=[/?#\s]|$)',
  caseSensitive: false,
);
final _facebookLink = RegExp(
  r'facebook\.com/([A-Za-z0-9][A-Za-z0-9.]{0,99})(?=[/?#\s]|$)',
  caseSensitive: false,
);
const _instagramPaths = {
  'p', 'reel', 'reels', 'tv', 'explore', 'stories', 'accounts', 'direct', //
  'about', 'legal', 'developer', 'web',
};
const _facebookPaths = {
  'share', 'sharer', 'sharer.php', 'groups', 'events', 'watch', 'reel', //
  'story.php', 'permalink.php', 'photo.php', 'photo', 'profile.php', //
  'pages', 'hashtag', 'login', 'help', 'policies', 'privacy',
};

String? _clean(String raw, {required bool facebook}) {
  final id = raw.replaceFirst(RegExp(r'\.+$'), '').toLowerCase();
  if (id.isEmpty || id.contains('..') || id.length > (facebook ? 100 : 30)) {
    return null;
  }
  if ((facebook ? _facebookPaths : _instagramPaths).contains(id)) return null;
  return id;
}

/// Accounts to follow, read from the notice and the post address.
///
/// Mentions on lines that talk about following come first. Other mentions
/// are used only when following is required and no line names an account,
/// because notices also mention friends, partners and hashtags. [skip] holds
/// handles that are never targets, such as the person's own friends.
List<FollowTarget> followTargets(
  String notice,
  String? post, {
  bool required = false,
  Set<String> skip = const {},
}) {
  final facebook = post?.startsWith('https://www.facebook.com/') ?? false;
  final platform = facebook ? 'facebook' : 'instagram';
  final named = <FollowTarget>[], other = <FollowTarget>[];
  void add(List<FollowTarget> into, String platform, String? id) {
    if (id == null || skip.contains(id)) return;
    final target = FollowTarget(platform, id);
    if (!named.contains(target) && !other.contains(target)) into.add(target);
  }

  // Lines, and Korean sentences: a period ends one only after Hangul, since
  // handles may end with a period too.
  for (final line in notice.split(RegExp(r'[\n\r]+|(?<=[!?。]|[가-힣]\.)\s+'))) {
    final follows = [for (final m in _followWords.allMatches(line)) m.start];
    final tags = [for (final m in _tagWords.allMatches(line)) m.start];
    int near(List<int> at, int i) => at.isEmpty
        ? 1 << 20
        : at.map((a) => (a - i).abs()).reduce((a, b) => a < b ? a : b);
    // On a follow line, a mention nearer a friend-tag word is a friend.
    List<FollowTarget> into(int i) =>
        follows.isNotEmpty && near(follows, i) <= near(tags, i) ? named : other;
    for (final m in _instagramLink.allMatches(line)) {
      add(into(m.start), 'instagram', _clean(m[1]!, facebook: false));
    }
    for (final m in _facebookLink.allMatches(line)) {
      add(into(m.start), 'facebook', _clean(m[1]!, facebook: true));
    }
    for (final m in _mention.allMatches(line)) {
      add(into(m.start), platform, _clean(m[1]!, facebook: facebook));
    }
  }
  // A Facebook post address names the page that posted it.
  if (facebook) {
    final page = RegExp(
      r'^https://www\.facebook\.com/([A-Za-z0-9][A-Za-z0-9.]{0,99})/(?:posts|videos)/',
    ).firstMatch(post!);
    if (page != null) add(named, 'facebook', _clean(page[1]!, facebook: true));
  }
  final out = named.isNotEmpty || !required ? named : other;
  return out.take(6).toList();
}

/// "팔로우할 계정": open each profile, tick the ones followed. Ticks are kept
/// on this phone so the step can be skipped next time.
class FollowChecklist extends StatelessWidget {
  const FollowChecklist({
    super.key,
    required this.targets,
    required this.followed,
    required this.onOpen,
    required this.onChanged,
  });

  final List<FollowTarget> targets;
  final Set<String> followed;
  final void Function(FollowTarget) onOpen;
  final void Function(FollowTarget, bool) onChanged;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final done = targets.where((t) => followed.contains(t.key)).length;
    final all = targets.isNotEmpty && done == targets.length;
    return Column(
      key: const Key('follow-list'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: Text('팔로우할 계정', style: theme.textTheme.titleSmall)),
            if (targets.isNotEmpty)
              Text(
                '$done / ${targets.length}',
                style: theme.textTheme.bodySmall,
              ),
          ],
        ),
        if (targets.isEmpty)
          const Padding(
            padding: EdgeInsets.only(top: 4),
            child: Text('공지에서 계정을 찾지 못했어요. 게시물을 열어 주최 계정을 팔로우해 주세요.'),
          ),
        for (final t in targets)
          ListTile(
            key: Key('follow-${t.key}'),
            dense: true,
            contentPadding: EdgeInsets.zero,
            leading: Checkbox(
              value: followed.contains(t.key),
              semanticLabel: '${t.label} 팔로우함',
              onChanged: (yes) => onChanged(t, yes == true),
            ),
            title: Text(t.label, maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Text(
              followed.contains(t.key) ? '${t.site} · 팔로우함' : t.site,
            ),
            trailing: followed.contains(t.key)
                ? TextButton(
                    onPressed: () => onOpen(t),
                    child: const Text('열기'),
                  )
                : OutlinedButton(
                    onPressed: () => onOpen(t),
                    child: const Text('프로필 열기'),
                  ),
          ),
        Text(
          all
              ? '모두 팔로우한 계정이에요. 바로 댓글로 넘어가세요.'
              : '프로필에서 직접 팔로우하고 돌아오면 팔로우했는지 물어볼게요. 체크한 계정은 이 휴대폰에만 기억해요.',
          style: theme.textTheme.bodySmall?.copyWith(
            color: all ? theme.colorScheme.primary : null,
          ),
        ),
      ],
    );
  }
}
