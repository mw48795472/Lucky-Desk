import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

/// Scrolls the main list until [target] is built, for cards below the
/// dashboard header.
Future<void> reveal(WidgetTester t, Finder target) async {
  if (target.evaluate().isNotEmpty) return;
  await t.scrollUntilVisible(
    target,
    300,
    scrollable: find.byType(Scrollable).first,
  );
}
