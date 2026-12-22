import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/design.dart';
import 'package:luck_bunny/sns.dart';

void main() {
  testWidgets('every SNS has a badge that loads', (t) async {
    expect(platformAssets.keys, containsAll([...snsNames, otherSns]));
    for (final file in platformAssets.values) {
      final data = await rootBundle.load('assets/platforms/$file.png');
      expect(data.lengthInBytes, greaterThan(500), reason: file);
    }
  });

  testWidgets('a card shows badges that screen readers can name', (t) async {
    final semantics = t.ensureSemantics();
    final event = {
      'id': '1',
      'title': '커피 이벤트',
      'state': 'open',
      'method': '댓글',
      'platform': '네이버폼',
      'steps': '인스타그램 팔로우 → 네이버폼 제출',
    };
    expect(eventBadges(event), ['인스타그램', '네이버폼']);
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: EventCard(event: event, onTap: () {}),
        ),
      ),
    );
    expect(find.byType(PlatformIcon), findsNWidgets(2));
    expect(find.bySemanticsLabel(RegExp('인스타그램')), findsWidgets);
    expect(find.byTooltip('네이버폼'), findsOneWidget);
    semantics.dispose();
  });

  testWidgets('an unknown platform keeps its text without a badge', (t) async {
    await t.pumpWidget(const MaterialApp(home: Tag('웹사이트', platform: '웹사이트')));
    expect(find.text('웹사이트'), findsOneWidget);
    expect(find.byType(PlatformIcon), findsNothing);
  });
}
