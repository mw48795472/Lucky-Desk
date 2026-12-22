import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';

void main() {
  final user = Snapshot({
    'account': 'bunny',
    'status': {'version': 1},
    'events': <Json>[],
  });

  test(
    'asks for a one-time code with the session and puts it in the fragment',
    () async {
      final calls = <(String, Json, String?)>[];
      final cloud = Cloud((op, body, key) async {
        calls.add((op, body, key));
        return {'code': 'A' * 43, 'expires': 60};
      });
      final link = await cloud.webHandoff(user);
      expect(link, '$origin/handoff#code=${'A' * 43}');
      expect(Uri.parse(link).query, isEmpty);
      expect(calls.single.$1, 'web-handoff');
      expect(calls.single.$2, {'action': 'issue'});
      expect(calls.single.$3, user.key);
    },
  );

  test('rejects a malformed code', () async {
    for (final code in ['short', 'A' * 42 + '!', 42, null]) {
      final cloud = Cloud((_, _, _) async => {'code': code});
      expect(() => cloud.webHandoff(user), throwsA(isA<CloudError>()));
    }
  });
}
