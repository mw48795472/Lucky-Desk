import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/main.dart' show Desk;
import 'package:luck_bunny/update_page.dart';
import 'package:luck_bunny/updates.dart';

const _channel = MethodChannel('app.luckbunny/updates');
const _hash =
    '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef';
const _latest = ApkRelease(version: '0.5.10', sha256: _hash, size: 45123456);
const _installArgs = {'version': '0.5.10', 'sha256': _hash, 'size': 45123456};

class _Device {
  String version = '0.5.9';
  ApkRelease? release = _latest;
  bool offline = false;
  bool failInstall = false;
  String result = 'installer';
  int checks = 0;
  final installs = <Object?>[];

  Future<ApkRelease?> check() async {
    checks++;
    if (offline) throw Exception('offline');
    return release;
  }

  Future<void> show(WidgetTester t) async {
    t.view.physicalSize = const Size(320, 720);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(_channel, (call) async {
      switch (call.method) {
        case 'info':
          return {'version': version, 'code': 20};
        case 'install':
          installs.add(call.arguments);
          if (failInstall) throw PlatformException(code: 'install_failed');
          return result;
        default:
          fail('Unexpected Android call ${call.method}');
      }
    });
    addTearDown(() => messenger.setMockMethodCallHandler(_channel, null));
    await t.pumpWidget(MaterialApp(home: UpdatePage(check: check)));
    await t.pumpAndSettle();
    expect(find.text('앱 업데이트'), findsOneWidget);
    expect(checks, 1);
    expect(installs, isEmpty);
  }
}

/// Account actions live in the sheet behind the "name님" button.
Future<void> openAccountFor(WidgetTester t, Finder target) async {
  final account = find.byKey(const Key('account'));
  if (target.evaluate().isEmpty && account.evaluate().isNotEmpty) {
    await t.tap(account);
    await t.pumpAndSettle();
  }
}

Future<void> _tap(WidgetTester t, String label) async {
  final button = find.text(label);
  await openAccountFor(t, button);
  await t.ensureVisible(button);
  await t.pumpAndSettle();
  await t.tap(button);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('update checks begin only when opened from login or dashboard', (
    t,
  ) async {
    final calls = <String>[];
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(_channel, (call) async {
      calls.add(call.method);
      throw PlatformException(code: 'info');
    });
    addTearDown(() => messenger.setMockMethodCallHandler(_channel, null));
    await t.pumpWidget(
      MaterialApp(
        home: Desk(
          transport: (op, body, key) async {
            calls.add(op);
            return {
              'account': 'demo',
              'status': {'version': 5},
              'events': [],
            };
          },
        ),
      ),
    );
    await t.pumpAndSettle();
    expect(calls, isEmpty);
    await _tap(t, '앱 업데이트');
    expect(calls, ['info']);
    await t.pageBack();
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField).first, 'demo');
    await t.enterText(find.byType(TextField).last, 'password');
    await _tap(t, '로그인');
    expect(calls, ['info', 'sign-in', 'data']);
    await _tap(t, '앱 업데이트');
    expect(calls, ['info', 'sign-in', 'data', 'info']);
    expect(find.text('업데이트 설치'), findsNothing);
  });

  testWidgets('permission and resume require a second deliberate install tap', (
    t,
  ) async {
    final device = _Device()..result = 'permission';
    await device.show(t);
    expect(find.textContaining('0.5.9'), findsWidgets);
    expect(find.textContaining('0.5.10'), findsWidgets);
    await _tap(t, '업데이트 설치');
    expect(device.installs, [_installArgs]);

    device.result = 'installer';
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await t.pumpAndSettle();
    expect(device.installs, [_installArgs]);
    await _tap(t, '업데이트 설치');
    expect(device.installs, [_installArgs, _installArgs]);
  });

  testWidgets('a failed native install allows an explicit retry', (t) async {
    final device = _Device()..failInstall = true;
    await device.show(t);
    await _tap(t, '업데이트 설치');
    expect(t.takeException(), isNull);
    expect(device.installs, [_installArgs]);
    device.failInstall = false;
    await _tap(t, '업데이트 설치');
    expect(device.installs, [_installArgs, _installArgs]);
  });

  testWidgets('failed checks offer manual retry without launching Android', (
    t,
  ) async {
    final device = _Device()..offline = true;
    await device.show(t);
    expect(t.takeException(), isNull);
    expect(find.text('업데이트 설치'), findsNothing);
    device.offline = false;
    await _tap(t, '다시 확인');
    expect(device.checks, 2);
    expect(find.textContaining('0.5.10'), findsWidgets);
    expect(find.text('업데이트 설치'), findsOneWidget);
    expect(device.installs, isEmpty);
  });

  testWidgets('no eligible public release offers no installation', (t) async {
    final device = _Device()..release = null;
    await device.show(t);
    expect(find.textContaining('공개된 업데이트가 없습니다'), findsOneWidget);
    expect(find.text('업데이트 설치'), findsNothing);
  });

  for (final version in ['0.5.10', '0.6.0']) {
    testWidgets('installed $version cannot be reinstalled or downgraded', (
      t,
    ) async {
      final device = _Device()..version = version;
      await device.show(t);
      expect(find.textContaining('최신 버전을 사용 중입니다'), findsOneWidget);
      expect(find.text('업데이트 설치'), findsNothing);
    });
  }
}
