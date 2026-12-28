import 'package:flutter/material.dart';
import 'cloud.dart';
import 'design.dart';

const _paper = Color(0xfff5f8f6);
const _line = Color(0xffeef3f0);
const _blueBg = Color(0xffe3ebff);
const _blue = Color(0xff3456b8);
const _sandBg = Color(0xfffff1dc);
const _sand = Color(0xff8a5200);

/// What the bunny says on the account sheet: saved events closing today
/// first, then tomorrow, then any saved event still waiting, else a greeting.
String bunnyTip(List<Json> events) {
  bool waiting(Json e) {
    final days = e['days'];
    return e['saved'] == true &&
        e['state'] == 'open' &&
        e['closed'] != true &&
        !(days is int && days < 0);
  }

  final saved = events.where(waiting).toList();
  final today = saved.where((e) => e['days'] == 0).length;
  if (today > 0) {
    return '저장한 이벤트 중 오늘 마감이 $today건 남았어요.\n놓치지 말고 응모해요!';
  }
  final tomorrow = saved.where((e) => e['days'] == 1).length;
  if (tomorrow > 0) {
    return '내일 마감하는 저장 이벤트가 $tomorrow건 있어요.\n미리 응모해 두면 마음이 편해요.';
  }
  if (saved.isNotEmpty) return '저장한 이벤트 ${saved.length}건이 응모를 기다려요.';
  return '오늘도 행운을 모아 볼까요?\n마음에 드는 이벤트를 저장해 보세요.';
}

/// 당첨률 for the stats row: "-" before the first entry, no trailing ".0".
String winRate(int played, int won) {
  if (played == 0) return '-';
  final text = (won * 100 / played).toStringAsFixed(1);
  return '${text.endsWith('.0') ? text.substring(0, text.length - 2) : text}%';
}

/// The bunny grows with the entries made: entries needed for each level.
const bunnyLevels = [
  (0, '새싹 토끼'),
  (5, '잎새 토끼'),
  (15, '클로버 토끼'),
  (30, '네잎클로버 토끼'),
  (100, '황금 클로버 토끼'),
];

/// The level for [played] entries, counted from 1, with the next level's
/// name and the entries still needed (null at the top level), and how far
/// along the current level is, from 0 to 1.
({int level, String name, (String, int)? next, double progress}) bunnyLevel(
  int played,
) {
  var i = 0;
  while (i + 1 < bunnyLevels.length && played >= bunnyLevels[i + 1].$1) {
    i++;
  }
  final (from, name) = bunnyLevels[i];
  if (i + 1 == bunnyLevels.length) {
    return (level: i + 1, name: name, next: null, progress: 1);
  }
  final (to, upcoming) = bunnyLevels[i + 1];
  return (
    level: i + 1,
    name: name,
    next: (upcoming, to - played),
    progress: (played - from) / (to - from),
  );
}

/// The "name님" sheet: a profile card with the bunny, then grouped menus.
/// A null callback shows its row disabled.
class AccountSheet extends StatelessWidget {
  const AccountSheet({
    super.key,
    required this.name,
    required this.synced,
    required this.events,
    this.settingsLabel = '계정 설정',
    this.notice,
    this.admin = false,
    this.onProfile,
    this.onSettings,
    this.onAlerts,
    this.onPc,
    this.onAdmin,
    this.onWeb,
    this.onUpdate,
    this.onPrivacy,
    this.onLogout,
  });

  final String name;
  final String synced;
  final List<Json> events;
  final String settingsLabel;
  final String? notice;
  final bool admin;
  final VoidCallback? onProfile;
  final VoidCallback? onSettings;
  final VoidCallback? onAlerts;
  final VoidCallback? onPc;
  final VoidCallback? onAdmin;
  final VoidCallback? onWeb;
  final VoidCallback? onUpdate;
  final VoidCallback? onPrivacy;
  final VoidCallback? onLogout;

  @override
  Widget build(BuildContext context) {
    final played = events.where((e) => e['state'] != 'open').length;
    final won = events.where((e) => e['state'] == 'won').length;
    return Container(
      decoration: const BoxDecoration(
        color: _paper,
        borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
      ),
      child: SafeArea(
        top: false,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 36,
                  height: 4,
                  decoration: BoxDecoration(
                    color: const Color(0xffc9d8d0),
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
              ),
              const SizedBox(height: 14),
              _hero(played, won),
              if (notice != null)
                Container(
                  margin: const EdgeInsets.only(top: 12),
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: _sandBg,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Text(notice!, style: const TextStyle(color: _sand)),
                ),
              const _Section('계정'),
              _Group([
                _Row(
                  icon: Icons.person_outline,
                  title: '내 정보',
                  subtitle: '이름 · 전화번호',
                  onTap: onProfile,
                ),
                _Row(
                  icon: Icons.manage_accounts_outlined,
                  title: settingsLabel,
                  subtitle: settingsLabel == '계정 설정'
                      ? '비밀번호 · 복구 이메일 · 계정 삭제'
                      : null,
                  onTap: onSettings,
                ),
                if (admin)
                  _Row(
                    key: const Key('admin'),
                    icon: Icons.admin_panel_settings_outlined,
                    title: '관리자',
                    subtitle: '회원 관리 · 수집기 상태',
                    onTap: onAdmin,
                  ),
              ]),
              const _Section('연결'),
              _Group([
                if (onAlerts != null)
                  _Row(
                    icon: Icons.notifications_outlined,
                    tint: _blueBg,
                    color: _blue,
                    title: '카카오톡 알림',
                    subtitle: '받을 알림과 시각 · 말로 설정하기',
                    onTap: onAlerts,
                  ),
                _Row(
                  icon: Icons.computer,
                  tint: _blueBg,
                  color: _blue,
                  title: 'PC 연결',
                  subtitle: 'PC 수집기 상태와 링크 탐색',
                  onTap: onPc,
                ),
                _Row(
                  icon: Icons.language,
                  tint: _blueBg,
                  color: _blue,
                  title: '웹에서 열기',
                  subtitle: '자동 로그인으로 웹앱을 열어요',
                  onTap: onWeb,
                ),
              ]),
              const _Section('앱'),
              _Group([
                _Row(
                  icon: Icons.system_update,
                  tint: _sandBg,
                  color: _sand,
                  title: '앱 업데이트',
                  onTap: onUpdate,
                ),
                _Row(
                  icon: Icons.privacy_tip_outlined,
                  tint: _sandBg,
                  color: _sand,
                  title: '개인정보처리방침',
                  onTap: onPrivacy,
                ),
              ]),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  foregroundColor: ink,
                  minimumSize: const Size.fromHeight(52),
                  side: const BorderSide(color: Color(0xffc9d8d0)),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16),
                  ),
                ),
                onPressed: onLogout,
                icon: const Icon(Icons.logout, size: 20),
                label: const Text(
                  '로그아웃',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _hero(int played, int won) {
    final grow = bunnyLevel(played);
    return Container(
      key: const Key('account-hero'),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: deep,
        borderRadius: BorderRadius.circular(28),
      ),
      child: Stack(
        children: [
          Positioned(
            right: -56,
            top: -14,
            child: Image.asset(
              'assets/usagi.webp',
              width: 200,
              excludeFromSemantics: true,
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                  // Keep the name clear of the gift-box bunny on the right.
                  padding: const EdgeInsets.only(right: 132),
                  child: Row(
                    children: [
                      Container(
                        width: 56,
                        height: 56,
                        alignment: Alignment.center,
                        decoration: const BoxDecoration(
                          color: Colors.white,
                          shape: BoxShape.circle,
                        ),
                        child: Image.asset(
                          'assets/bunny.png',
                          width: 50,
                          semanticLabel: 'Luck Bunny 캐릭터',
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              name,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Container(
                              key: const Key('bunny-level'),
                              padding: const EdgeInsets.symmetric(
                                horizontal: 9,
                                vertical: 2,
                              ),
                              decoration: BoxDecoration(
                                color: glow,
                                borderRadius: BorderRadius.circular(999),
                              ),
                              child: Text(
                                'Lv.${grow.level} ${grow.name}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  color: deep,
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 4),
                Padding(
                  padding: const EdgeInsets.only(left: 22),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: CustomPaint(
                      size: const Size(14, 8),
                      painter: _Tail(),
                    ),
                  ),
                ),
                Container(
                  key: const Key('bunny-tip'),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 10,
                  ),
                  decoration: BoxDecoration(
                    color: mint,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Text(
                    bunnyTip(events),
                    style: const TextStyle(
                      color: deep,
                      fontSize: 14,
                      height: 1.45,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        grow.next == null
                            ? '최고 레벨이에요. 계속 행운을 모아요!'
                            : '다음 레벨 ${grow.next!.$1}까지',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: mint, fontSize: 13),
                      ),
                    ),
                    if (grow.next != null)
                      Text(
                        '응모 ${grow.next!.$2}건',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 13,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 6),
                ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(
                    value: grow.progress,
                    minHeight: 8,
                    color: glow,
                    backgroundColor: Colors.white.withValues(alpha: 0.18),
                    semanticsLabel: '레벨 진행',
                  ),
                ),
                const SizedBox(height: 14),
                Container(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: Row(
                    children: [
                      _Stat('응모', '$played', unit: '건'),
                      _Stat('당첨', '$won', unit: '건'),
                      _Stat('당첨률', winRate(played, won)),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  synced,
                  textAlign: TextAlign.right,
                  style: const TextStyle(color: mint, fontSize: 12),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Tail extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final path = Path()
      ..moveTo(0, size.height)
      ..lineTo(size.width / 2, 0)
      ..lineTo(size.width, size.height)
      ..close();
    canvas.drawPath(path, Paint()..color = mint);
  }

  @override
  bool shouldRepaint(_Tail old) => false;
}

class _Stat extends StatelessWidget {
  const _Stat(this.label, this.value, {this.unit = ''});

  final String label;
  final String value;
  final String unit;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Semantics(
      key: Key('stat-$label'),
      container: true,
      label: '$label $value$unit',
      excludeSemantics: true,
      child: Column(
        children: [
          Text(label, style: const TextStyle(color: mint, fontSize: 12)),
          const SizedBox(height: 2),
          Text(
            value,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 20,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    ),
  );
}

class _Section extends StatelessWidget {
  const _Section(this.label);

  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(6, 18, 6, 6),
    child: Text(label, style: const TextStyle(color: muted, fontSize: 12)),
  );
}

class _Group extends StatelessWidget {
  const _Group(this.rows);

  final List<Widget> rows;

  @override
  Widget build(BuildContext context) => Material(
    color: Colors.white,
    clipBehavior: Clip.antiAlias,
    borderRadius: BorderRadius.circular(20),
    child: Column(
      children: [
        for (final (i, row) in rows.indexed) ...[
          if (i > 0) const Divider(height: 1, thickness: 1, color: _line),
          row,
        ],
      ],
    ),
  );
}

class _Row extends StatelessWidget {
  const _Row({
    super.key,
    required this.icon,
    required this.title,
    this.subtitle,
    this.tint = mint,
    this.color = pine,
    this.onTap,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final Color tint;
  final Color color;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final on = onTap != null;
    return ListTile(
      enabled: on,
      onTap: onTap,
      minTileHeight: 56,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16),
      leading: Container(
        width: 36,
        height: 36,
        decoration: BoxDecoration(
          color: tint,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Icon(icon, size: 20, color: color),
      ),
      title: Text(
        title,
        style: TextStyle(
          color: on ? ink : ink.withValues(alpha: 0.38),
          fontSize: 15,
          fontWeight: FontWeight.w700,
        ),
      ),
      subtitle: subtitle == null
          ? null
          : Text(subtitle!, style: const TextStyle(color: muted, fontSize: 12)),
      trailing: const Icon(Icons.chevron_right, color: muted),
    );
  }
}
