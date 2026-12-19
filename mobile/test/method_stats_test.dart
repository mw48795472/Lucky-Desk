import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/main.dart';

void main() {
  test('win rate counts only decided results per entry type', () {
    final rows = MethodStats.rows([
      {'method': '설문', 'state': 'won'},
      {'method': '설문', 'state': 'lost'},
      {'method': '설문', 'state': 'entered'},
      {'method': '퀴즈', 'state': 'open'},
      {'method': '', 'state': 'won'},
    ]);
    expect(rows, [('설문', 3, 1, 1), ('기타', 1, 1, 0)]);
  });
  testWidgets('radar draws the six types with their entry counts', (t) async {
    await t.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: MethodStats(
            events: [
              {'method': '설문', 'state': 'won'},
              {'method': '설문', 'state': 'entered'},
              {'method': '퀴즈', 'state': 'lost'},
            ],
          ),
        ),
      ),
    );
    final painter = t
        .widgetList<CustomPaint>(find.byType(CustomPaint))
        .map((w) => w.painter)
        .whereType<RadarPainter>()
        .single;
    expect(painter.counts, {
      '설문': 2,
      '퀴즈': 1,
      '댓글': 0,
      '팔로우': 0,
      '인증': 0,
      '간편응모': 0,
    });
    expect(t.takeException(), isNull);
  });
}
