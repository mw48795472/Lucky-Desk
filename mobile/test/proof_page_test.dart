import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/proof_page.dart';

const _channel = MethodChannel('app.luckbunny/proof');
const _subscribe = 'https://www.youtube.com/@bunny';
const _entry = 'https://docs.google.com/forms/d/e/123456789abcdef/viewform';
final _image = find.byKey(const ValueKey('proof-image'));

// Render entirely in memory. No real screenshot, permissions or gallery access.
Future<Uint8List> _sample() async {
  final recorder = ui.PictureRecorder();
  final canvas = ui.Canvas(recorder);
  canvas.drawColor(const Color(0xffeef8ff), BlendMode.src);
  canvas.drawRect(
    const Rect.fromLTWH(64, 44, 32, 32),
    Paint()..color = const Color(0xffd82c56),
  );
  final picture = recorder.endRecording();
  final image = await picture.toImage(160, 120);
  final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
  image.dispose();
  picture.dispose();
  return Uint8List.sublistView(bytes!);
}

// Decode the actual bytes handed to Android rather than inspecting the overlay.
Future<({int width, int height, int middle, int corner})> _pixels(
  Uint8List png,
) async {
  final codec = await ui.instantiateImageCodec(png);
  final frame = await codec.getNextFrame();
  codec.dispose();
  final image = frame.image;
  final width = image.width, height = image.height;
  final rgba = (await image.toByteData(format: ui.ImageByteFormat.rawRgba))!;
  image.dispose();
  return (
    width: width,
    height: height,
    middle: rgba.getUint32(4 * ((height ~/ 2) * width + width ~/ 2)),
    corner: rgba.getUint32(0),
  );
}

class _Host {
  Uint8List? photo;
  bool saveOk = true;
  String? fail;
  final calls = <MethodCall>[];
  final opened = <String>[];

  Future<void> show(
    WidgetTester t, {
    String subscribe = _subscribe,
    String entry = _entry,
  }) async {
    t.view.physicalSize = const Size(320, 720);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final messenger = t.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(_channel, (call) async {
      calls.add(call);
      if (call.method == fail) throw PlatformException(code: 'unavailable');
      switch (call.method) {
        case 'pick':
          return photo;
        case 'save':
          return saveOk;
        default:
          throw UnsupportedError(call.method);
      }
    });
    addTearDown(() => messenger.setMockMethodCallHandler(_channel, null));
    await t.pumpWidget(
      MaterialApp(
        home: ProofPage(
          event: {
            'id': 'q1',
            'title': '채널 구독 이벤트',
            'url': subscribe,
            'directUrl': entry,
          },
          open: (_, url) async => opened.add(url),
        ),
      ),
    );
    await t.pumpAndSettle();
    expect(find.text('구독 인증 캡처'), findsOneWidget);
    expect(calls, isEmpty);
    expect(opened, isEmpty);
  }

  Future<void> pick(WidgetTester t) async {
    photo = (await t.runAsync(_sample))!;
    await _tap(
      t,
      find.text('캡처 이미지 선택'),
      until: () => _image.evaluate().isNotEmpty,
    );
    expect(_image, findsOneWidget);
    expect(calls.single.method, 'pick');
  }

  Future<Uint8List> save(WidgetTester t) async {
    final count = calls.length;
    await _tap(t, find.text('PNG 저장'), until: () => calls.length > count);
    expect(calls.length, count + 1);
    expect(calls.last.method, 'save');
    final bytes = calls.last.arguments as Uint8List;
    expect(bytes.take(8), [137, 80, 78, 71, 13, 10, 26, 10]);
    return bytes;
  }
}

Future<void> _tap(
  WidgetTester t,
  Finder target, {
  bool Function()? until,
}) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pump();
  // Flutter's image codec and rasterizer complete outside the test clock.
  if (until != null) {
    for (int i = 0; i < 100 && !until(); i++) {
      await t.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 10)),
      );
      await t.pump(const Duration(milliseconds: 16));
    }
    expect(until(), isTrue);
  }
  await t.pumpAndSettle();
}

Future<void> _selectCenter(WidgetTester t) async {
  await t.ensureVisible(_image);
  await t.pumpAndSettle();
  final rect = t.getRect(_image);
  Offset point(double f) =>
      rect.topLeft + Offset(rect.width * f, rect.height * f);
  final gesture = await t.startGesture(point(.15));
  await gesture.moveTo(point(.32));
  await t.pump();
  await gesture.moveTo(point(.85));
  await gesture.up();
  await t.pumpAndSettle();
}

void main() {
  testWidgets(
    'default redaction is opaque in the exported PNG and undo restores its pixels',
    (t) async {
      final host = _Host();
      await host.show(t);
      await host.pick(t);
      await _selectCenter(t);
      final redacted = await host.save(t);
      expect(await t.runAsync(() => _pixels(redacted)), (
        width: 160,
        height: 120,
        middle: 0x000000ff,
        corner: 0xeef8ffff,
      ));
      await _tap(t, find.byTooltip('되돌리기'));
      final restored = await host.save(t);
      expect(await t.runAsync(() => _pixels(restored)), (
        width: 160,
        height: 120,
        middle: 0xd82c56ff,
        corner: 0xeef8ffff,
      ));
      expect(host.opened, isEmpty);
    },
  );

  testWidgets(
    'cropping reduces both dimensions and cancelling save leaves the image editable',
    (t) async {
      final host = _Host()..saveOk = false;
      await host.show(t);
      await host.pick(t);
      await _tap(t, find.text('자르기'));
      await _selectCenter(t);
      final cancelled = await host.save(t);
      final pixels = (await t.runAsync(() => _pixels(cancelled)))!;
      expect(pixels.width, inInclusiveRange(16, 159));
      expect(pixels.height, inInclusiveRange(16, 119));
      expect(pixels.middle, 0xd82c56ff);
      expect(_image, findsOneWidget);
      expect(find.textContaining('저장을 취소했습니다'), findsOneWidget);
      await _tap(t, find.byTooltip('다른 이미지 선택'));
      await _tap(t, find.text('계속 편집'));
      expect(host.calls.map((call) => call.method), ['pick', 'save']);
      host.saveOk = true;
      final retry = await host.save(t);
      expect(await t.runAsync(() => _pixels(retry)), pixels);
      expect(find.textContaining('PNG를 저장했습니다'), findsOneWidget);
      expect(host.opened, isEmpty);
    },
  );

  testWidgets(
    'picker cancellation or failure never saves or opens an external app',
    (t) async {
      final host = _Host();
      await host.show(t);
      await _tap(t, find.text('캡처 이미지 선택'));
      expect(_image, findsNothing);
      host.fail = 'pick';
      await _tap(t, find.text('캡처 이미지 선택'));
      expect(t.takeException(), isNull);
      expect(_image, findsNothing);
      expect(host.calls.map((call) => call.method), ['pick', 'pick']);
      expect(host.opened, isEmpty);
    },
  );

  testWidgets(
    'subscription and entry destinations open only when explicitly requested',
    (t) async {
      final host = _Host();
      await host.show(t);
      await _tap(t, find.text('구독 페이지 열기'));
      expect(host.opened, [_subscribe]);
      await _tap(t, find.text('응모 페이지 열기'));
      expect(host.opened, [_subscribe, _entry]);
      expect(host.calls, isEmpty);
    },
  );

  testWidgets('lookalike domains never become actionable links', (t) async {
    final host = _Host();
    await host.show(
      t,
      subscribe: 'https://www.youtube.com.example.org/@bunny',
      entry:
          'https://docs.google.com.example.org/forms/d/e/123456789abcdef/viewform',
    );
    expect(find.text('구독 페이지 열기'), findsNothing);
    expect(find.text('응모 페이지 열기'), findsNothing);
    expect(find.text('캡처 이미지 선택'), findsOneWidget);
  });
}
