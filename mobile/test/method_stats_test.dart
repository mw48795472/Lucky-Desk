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
}
