import 'package:flutter/material.dart';

import 'cloud.dart' show Json;
import 'phone_store.dart';

/// An account the event asks people to follow, opened as a profile link.
class FollowTarget {
  const FollowTarget(this.platform, this.id, [this.name = '']);

  /// 'instagram', 'facebook' or 'kakao'.
  final String platform;

  /// Lower-case username or page name, without "@". A KakaoTalk channel has
  /// an address such as "_LxixfhC" instead, where case matters, and a [name].
  final String id;
  final String name;
  bool get channel => platform == 'kakao';

  /// What the phone remembers once the person says they follow it.
  String get key => '$platform:$id';
  String get label => !channel
      ? '@$id'
      : name.isEmpty
      ? '카카오톡 채널'
      : name;
  String get site => switch (platform) {
    'facebook' => '페이스북',
    'kakao' => '카카오톡 채널',
    _ => '인스타그램',
  };
  String get url => switch (platform) {
    'facebook' => 'https://www.facebook.com/$id',
    'kakao' => 'https://pf.kakao.com/$id/friend',
    _ => 'https://www.instagram.com/$id/',
  };
  String get done => channel ? '추가함' : '팔로우함';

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

final _channelStep = RegExp(
  r'(?:카카오톡?|카톡)\s*(?:공식\s*)?(?:플러스\s*)?(?:채널|친구|플친)[을를]?\s*(?:친구\s*)?(?:추가|등록|맺기)|플친\s*(?:추가|맺기)',
);
final _channelLink = RegExp(
  r'https?://pf\.kakao\.com/(_[A-Za-z0-9]{3,20})(?:/friend)?(?![A-Za-z0-9_/-])',
);
const _channelLabel = '카카오톡 채널 추가 · ';

/// Whether the event asks people to add a KakaoTalk channel.
bool needsChannel(Json event) => ['title', 'steps', 'details', 'description']
    .any((key) => _channelStep.hasMatch(event[key]?.toString() ?? ''));

/// The channels to add: the one the web confirmed by name, or else the ones
/// linked in the notice itself.
List<FollowTarget> channelTargets(Json event) {
  if (!needsChannel(event)) return const [];
  final out = <FollowTarget>{};
  final related = event['relatedLinks'];
  for (final item in related is List ? related : const []) {
    if (item is! List || item.length != 2) continue;
    final label = item[0].toString();
    final link = _channelLink.matchAsPrefix(item[1].toString());
    if (link != null && label.startsWith(_channelLabel)) {
      final name = label.substring(_channelLabel.length).trim();
      out.add(FollowTarget('kakao', link[1]!, name));
    }
  }
  if (out.isEmpty) {
    for (final key in ['steps', 'details', 'description']) {
      for (final m in _channelLink.allMatches(event[key]?.toString() ?? '')) {
        out.add(FollowTarget('kakao', m[1]!));
      }
    }
  }
  return out.take(6).toList();
}

/// Back from a profile or channel: did the person follow or add it?
Future<bool> askFollow(BuildContext context, FollowTarget target) async {
  final channel = target.channel;
  final yes = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(channel ? '${target.label} 채널 추가했어요?' : '${target.label} 팔로우했어요?'),
      content: Text(
        channel
            ? '추가했다면 이 휴대폰에 기억해 둘게요. 다음 이벤트에서는 이 채널을 건너뛰어요.'
            : '팔로우했다면 이 휴대폰에 기억해 둘게요. 다음 이벤트에서는 이 계정을 건너뛰어요.',
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: const Text('아직이에요'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(channel ? '추가했어요' : '팔로우했어요'),
        ),
      ],
    ),
  );
  return yes == true;
}

/// The channel checklist of the event detail, for events entered without the
/// comment page. It keeps its ticks in the same place as that page.
class ChannelCard extends StatefulWidget {
  const ChannelCard({
    super.key,
    required this.event,
    required this.account,
    required this.store,
    required this.open,
  });

  final Json event;
  final String account;
  final PhoneStore store;
  final Future<void> Function(BuildContext, String) open;

  @override
  State<ChannelCard> createState() => _ChannelCardState();
}

class _ChannelCardState extends State<ChannelCard> with WidgetsBindingObserver {
  Set<String> followed = {};
  FollowTarget? opened;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    reload();
  }

  /// The comment page may have changed the ticks since the last build.
  @override
  void didUpdateWidget(ChannelCard old) {
    super.didUpdateWidget(old);
    reload();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> reload() async {
    final saved = await widget.store.follows(widget.account);
    if (mounted) setState(() => followed = saved);
  }

  Future<void> tick(FollowTarget target, bool yes) async {
    final saved = {...await widget.store.follows(widget.account)};
    yes ? saved.add(target.key) : saved.remove(target.key);
    await widget.store.saveFollows(widget.account, saved);
    if (mounted) setState(() => followed = saved);
  }

  @override
  Future<void> didChangeAppLifecycleState(AppLifecycleState state) async {
    final target = opened;
    if (state != AppLifecycleState.resumed ||
        target == null ||
        !mounted ||
        ModalRoute.of(context)?.isCurrent != true) {
      return;
    }
    opened = null;
    if (followed.contains(target.key)) return;
    if (await askFollow(context, target)) await tick(target, true);
  }

  @override
  Widget build(BuildContext context) => FollowChecklist(
    channels: true,
    targets: channelTargets(widget.event),
    followed: followed,
    onOpen: (target) {
      opened = target;
      widget.open(context, target.url);
    },
    onChanged: tick,
  );
}

/// "팔로우할 계정": open each profile, tick the ones followed. Ticks are kept
/// on this phone so the step can be skipped next time. With [channels] it
/// lists KakaoTalk channels to add instead.
class FollowChecklist extends StatelessWidget {
  const FollowChecklist({
    super.key,
    this.channels = false,
    required this.targets,
    required this.followed,
    required this.onOpen,
    required this.onChanged,
  });

  final bool channels;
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
      key: Key(channels ? 'channel-list' : 'follow-list'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                channels ? '추가할 카카오톡 채널' : '팔로우할 계정',
                style: theme.textTheme.titleSmall,
              ),
            ),
            if (targets.isNotEmpty)
              Text(
                '$done / ${targets.length}',
                style: theme.textTheme.bodySmall,
              ),
          ],
        ),
        if (targets.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Text(
              channels
                  ? '이름이 정확히 같은 채널을 찾지 못했어요. 공지에 적힌 채널을 카카오톡에서 검색해 주세요.'
                  : '공지에서 계정을 찾지 못했어요. 게시물을 열어 주최 계정을 팔로우해 주세요.',
            ),
          ),
        for (final t in targets)
          ListTile(
            key: Key('follow-${t.key}'),
            dense: true,
            contentPadding: EdgeInsets.zero,
            leading: Checkbox(
              value: followed.contains(t.key),
              semanticLabel: '${t.label} ${t.done}',
              onChanged: (yes) => onChanged(t, yes == true),
            ),
            title: Text(t.label, maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Text(
              followed.contains(t.key) ? '${t.site} · ${t.done}' : t.site,
            ),
            trailing: followed.contains(t.key)
                ? TextButton(
                    onPressed: () => onOpen(t),
                    child: const Text('열기'),
                  )
                : OutlinedButton(
                    onPressed: () => onOpen(t),
                    child: Text(channels ? '채널 추가 열기' : '프로필 열기'),
                  ),
          ),
        if (!channels || targets.isNotEmpty) Text(
          channels
              ? all
                    ? '이미 추가한 채널이에요. 다음 단계로 넘어가세요.'
                    : '카카오톡에서 직접 추가하고 돌아오면 추가했는지 물어볼게요. 추가하면 광고 메시지가 올 수 있어요.'
              : all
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
