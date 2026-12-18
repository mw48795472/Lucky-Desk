import 'dart:ui' as ui;

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'cloud.dart' show Json;
import 'proof_links.dart';

/// This route has no authenticated client, WebView, or access to event records.
class ProofPage extends StatefulWidget {
  final Json event;
  final Future<void> Function(BuildContext, String) open;
  const ProofPage({super.key, required this.event, required this.open});

  static Future<void> show(
    BuildContext context,
    Json event,
    Future<void> Function(BuildContext, String) open,
  ) {
    FocusScope.of(context).unfocus();
    return Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => ProofPage(event: event, open: open),
      ),
    );
  }

  @override
  State<ProofPage> createState() => _ProofPageState();
}

/// All coordinates are integral pixels in the original image. Cropping never
/// moves an existing mask, even after later crops or undo.
class _Frame {
  final Rect area;
  final List<Rect> masks;
  const _Frame(this.area, [this.masks = const []]);

  void render(Canvas canvas, ui.Image image) {
    canvas.save();
    canvas.translate(-area.left, -area.top);
    canvas.clipRect(area, doAntiAlias: false);
    canvas.drawImage(
      image,
      Offset.zero,
      Paint()..filterQuality = FilterQuality.none,
    );
    final black = Paint()
      ..color = Colors.black
      ..isAntiAlias = false
      ..blendMode = BlendMode.src;
    for (final mask in masks) {
      canvas.drawRect(mask, black);
    }
    canvas.restore();
  }

  Future<Uint8List> flatten(ui.Image image) async {
    final recorder = ui.PictureRecorder();
    render(Canvas(recorder), image);
    final picture = recorder.endRecording();
    try {
      final result = await picture.toImage(
        area.width.toInt(),
        area.height.toInt(),
      );
      try {
        final png = await result.toByteData(format: ui.ImageByteFormat.png);
        if (png == null || png.lengthInBytes > 32 * 1024 * 1024)
          throw const FormatException();
        return png.buffer.asUint8List(png.offsetInBytes, png.lengthInBytes);
      } finally {
        result.dispose();
      }
    } finally {
      picture.dispose();
    }
  }
}

class _Preview extends CustomPainter {
  final ui.Image image;
  final _Frame frame;
  final Rect? selection;
  final bool crop;
  const _Preview(this.image, this.frame, this.selection, this.crop);
  @override
  void paint(Canvas canvas, Size size) {
    canvas.save();
    canvas.scale(
      size.width / frame.area.width,
      size.height / frame.area.height,
    );
    frame.render(canvas, image);
    canvas.restore();
    final r = selection;
    if (r == null) return;
    if (crop) {
      canvas.drawPath(
        Path()
          ..fillType = PathFillType.evenOdd
          ..addRect(Offset.zero & size)
          ..addRect(r),
        Paint()..color = Colors.black54,
      );
    } else {
      canvas.drawRect(r, Paint()..color = Colors.black);
    }
    canvas.drawRect(
      r,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = const Color(0xff54f1c0),
    );
  }

  @override
  bool shouldRepaint(_Preview old) =>
      image != old.image ||
      frame != old.frame ||
      crop != old.crop ||
      selection != old.selection;
}

class _ProofPageState extends State<ProofPage> {
  static const channel = MethodChannel('app.luckbunny/proof');
  late final channels = proofChannels(widget.event),
      forms = proofForms(widget.event);
  final history = <_Frame>[];
  ui.Image? image;
  _Frame? exported;
  bool busy = false, crop = false;
  Offset? start;
  Rect? selection;
  String? notice, error;

  bool get dirty =>
      history.isNotEmpty &&
      history.last != exported &&
      (history.length > 1 || exported != null);

  @override
  void dispose() {
    image?.dispose();
    super.dispose();
  }

  Future<bool> discard() async {
    if (!dirty) return true;
    return await showDialog<bool>(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('저장하지 않은 편집 내용을 지울까요?'),
            content: const Text('원본과 이미 저장한 PNG 파일은 그대로 유지됩니다.'),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx, false),
                child: const Text('계속 편집'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('편집 내용 지우기'),
              ),
            ],
          ),
        ) ??
        false;
  }

  Future<void> run(Future<void> Function() action) async {
    if (!mounted || busy) return;
    setState(() {
      busy = true;
      notice = error = null;
      selection = null;
      start = null;
    });
    try {
      await action();
    } on PlatformException catch (e) {
      error = e.message ?? '파일 선택을 완료하지 못했습니다.';
    } on MissingPluginException {
      error = '안드로이드 앱에서 이용할 수 있습니다.';
    } catch (_) {
      error = '이미지를 처리할 수 없습니다. 크기와 형식을 확인하세요.';
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> pick() async {
    if (!await discard()) return;
    await run(() async {
      final png = await channel.invokeMethod<Uint8List>('pick');
      if (png == null || !mounted) return;
      final codec = await ui.instantiateImageCodec(png);
      try {
        final next = (await codec.getNextFrame()).image;
        if (!mounted) {
          next.dispose();
          return;
        }
        if (next.width > 2560 || next.height > 2560) {
          next.dispose();
          throw const FormatException();
        }
        image?.dispose();
        image = next;
        exported = null;
        crop = false;
        history
          ..clear()
          ..add(
            _Frame(
              Rect.fromLTWH(
                0,
                0,
                next.width.toDouble(),
                next.height.toDouble(),
              ),
            ),
          );
      } finally {
        codec.dispose();
      }
    });
  }

  Future<void> save() => run(() async {
    final current = history.last;
    final bytes = await current.flatten(image!);
    if (!mounted) return;
    if (await channel.invokeMethod<bool>('save', bytes) == true) {
      exported = current;
      notice = 'PNG를 저장했습니다. 응모 페이지에서 직접 첨부하세요.';
    } else {
      notice = '저장을 취소했습니다. 편집한 내용은 그대로 있습니다.';
    }
  });

  void finish(Size size) {
    final box = selection;
    start = null;
    selection = null;
    if (box == null || box.width < 4 || box.height < 4) return;
    error = notice = null;
    final frame = history.last;
    final r = frame.area;
    final x = r.width / size.width, y = r.height / size.height;
    final pixels = Rect.fromLTRB(
      r.left + (box.left * x).floor(),
      r.top + (box.top * y).floor(),
      r.left + (box.right * x).ceil(),
      r.top + (box.bottom * y).ceil(),
    ).intersect(r);
    if (crop) {
      if (pixels.width < 16 || pixels.height < 16) {
        error = '남길 부분을 조금 더 크게 선택하세요.';
        return;
      }
      if (pixels != r) history.add(_Frame(pixels, frame.masks));
    } else {
      history.add(_Frame(r, [...frame.masks, pixels]));
    }
  }

  Widget board() => ColoredBox(
    color: const Color(0xff15211f),
    child: LayoutBuilder(
      builder: (context, c) {
        final frame = history.last;
        final size = applyBoxFit(
          BoxFit.contain,
          frame.area.size,
          c.biggest,
        ).destination;
        return Center(
          child: Semantics(
            label: '캡처 이미지 편집 영역',
            image: true,
            child: GestureDetector(
              key: const ValueKey('proof-image'),
              behavior: HitTestBehavior.opaque,
              dragStartBehavior: DragStartBehavior.down,
              onPanStart: (d) => setState(() {
                start = d.localPosition;
              }),
              onPanUpdate: (d) {
                if (start == null) return;
                setState(
                  () => selection = Rect.fromPoints(
                    start!,
                    d.localPosition,
                  ).intersect(Offset.zero & size),
                );
              },
              onPanEnd: (_) => setState(() => finish(size)),
              onPanCancel: () => setState(() {
                start = null;
                selection = null;
              }),
              child: CustomPaint(
                size: size,
                painter: _Preview(image!, frame, selection, crop),
              ),
            ),
          ),
        );
      },
    ),
  );

  Widget status() => Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      if (busy) const LinearProgressIndicator(),
      if (error != null || notice != null)
        Semantics(
          liveRegion: true,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 6, 12, 6),
            child: Text(
              error ?? notice!,
              style: TextStyle(
                color: error != null
                    ? Theme.of(context).colorScheme.error
                    : Theme.of(context).colorScheme.primary,
              ),
            ),
          ),
        ),
    ],
  );

  Widget tools() => Padding(
    padding: const EdgeInsets.fromLTRB(10, 0, 10, 8),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Wrap(
          alignment: WrapAlignment.center,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 6,
          children: [
            for (final value in [false, true])
              ChoiceChip(
                showCheckmark: false,
                avatar: Icon(value ? Icons.crop : Icons.block, size: 18),
                label: Text(value ? '자르기' : '가리기'),
                selected: crop == value,
                onSelected: (_) => setState(() {
                  crop = value;
                  notice = error = null;
                }),
              ),
            IconButton(
              tooltip: '되돌리기',
              icon: const Icon(Icons.undo),
              onPressed: history.length < 2
                  ? null
                  : () => setState(() {
                      history.removeLast();
                      notice = error = null;
                    }),
            ),
          ],
        ),
        Text(
          crop ? '남길 부분을 드래그하세요. 바깥쪽이 잘립니다.' : '숨길 부분을 드래그하세요. 검은색으로 가려집니다.',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    ),
  );

  Widget link(String title, String address) => Card(
    elevation: 0,
    color: Theme.of(context).colorScheme.surface,
    child: ListTile(
      onTap: () => widget.open(context, address),
      title: Text(title),
      subtitle: Text(
        address.replaceFirst('https://', ''),
        maxLines: 2,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: const Icon(Icons.open_in_new),
    ),
  );

  Future<void> openForm() async {
    if (forms.length == 1) {
      await widget.open(context, forms.first);
      return;
    }
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      useSafeArea: true,
      builder: (ctx) => ListView(
        shrinkWrap: true,
        children: [for (final address in forms) link('응모 페이지 열기', address)],
      ),
    );
  }

  Widget actions() => Padding(
    padding: const EdgeInsets.fromLTRB(10, 6, 10, 8),
    child: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Wrap(
          alignment: WrapAlignment.center,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 6,
          children: [
            FilledButton.icon(
              onPressed: save,
              icon: const Icon(Icons.save_alt, size: 18),
              label: const Text('PNG 저장'),
            ),
            if (forms.isNotEmpty)
              TextButton(onPressed: openForm, child: const Text('응모 페이지 열기')),
          ],
        ),
        Text(
          '개인정보를 확인하고 새 파일로 저장한 뒤 외부 브라우저에서 직접 첨부하세요.',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    ),
  );

  Widget editor() => LayoutBuilder(
    builder: (context, c) {
      if (c.maxWidth >= 600 && c.maxWidth > c.maxHeight) {
        return Row(
          children: [
            Expanded(child: board()),
            SizedBox(
              width: 274,
              child: SingleChildScrollView(
                child: Column(children: [tools(), status(), actions()]),
              ),
            ),
          ],
        );
      }
      final minHeight = MediaQuery.textScalerOf(context).scale(500);
      final content = Column(
        children: [
          tools(),
          Expanded(child: board()),
          status(),
          actions(),
        ],
      );
      return c.maxHeight >= minHeight
          ? content
          : SingleChildScrollView(
              child: SizedBox(height: minHeight, child: content),
            );
    },
  );

  Widget intro() {
    final theme = Theme.of(context);
    final title = widget.event['title'];
    return Align(
      alignment: Alignment.topCenter,
      child: SingleChildScrollView(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 600),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (title is String)
                Text(
                  title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.titleMedium,
                ),
              const SizedBox(height: 14),
              Material(
                color: theme.colorScheme.primaryContainer,
                borderRadius: BorderRadius.circular(20),
                child: Padding(
                  padding: const EdgeInsets.all(18),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '구독 중인 화면을 준비하세요',
                        style: theme.textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 8),
                      const Text(
                        '채널 이름과 구독 상태가 보일 때 전원 버튼과 볼륨 낮추기 버튼을 동시에 누르세요. 캡처한 뒤 앱으로 돌아오세요.',
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 8),
              if (channels.isNotEmpty)
                link('구독 페이지 열기', channels.first)
              else
                const Padding(
                  padding: EdgeInsets.all(8),
                  child: Text('이벤트 공지에서 구독할 채널을 확인해 주세요.'),
                ),
              if (channels.length > 1)
                ExpansionTile(
                  title: const Text('다른 채널 보기'),
                  children: [
                    for (final address in channels.skip(1))
                      link('구독 페이지 열기', address),
                  ],
                ),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: pick,
                icon: const Icon(Icons.add_photo_alternate_outlined),
                label: const Text('캡처 이미지 선택'),
              ),
              status(),
              const SizedBox(height: 12),
              const Text(
                '이름과 알림 등 불필요한 정보는 잘라내거나 가리세요. 원본은 유지되며 저장 위치를 고르면 별도의 PNG 파일이 만들어집니다.',
              ),
              const SizedBox(height: 8),
              Text(
                '사진은 앱 메모리에서만 편집하며 서버로 보내지 않습니다. 응모 상태도 자동으로 바뀌지 않습니다.',
                style: theme.textTheme.bodySmall,
              ),
              const Divider(height: 28),
              const Text('저장한 PNG는 외부 브라우저에서 응모 양식에 직접 첨부하세요.'),
              for (final form in forms) link('응모 페이지 열기', form),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => PopScope<void>(
    canPop: !busy && !dirty,
    onPopInvokedWithResult: (didPop, _) async {
      if (!didPop && !busy && await discard() && context.mounted)
        Navigator.pop(context);
    },
    child: Scaffold(
      appBar: AppBar(
        title: const Text('구독 인증 캡처', style: TextStyle(fontSize: 18)),
        actions: [
          if (image != null)
            IconButton(
              tooltip: '다른 이미지 선택',
              onPressed: busy ? null : pick,
              icon: const Icon(Icons.add_photo_alternate_outlined),
            ),
        ],
      ),
      body: SafeArea(
        child: AbsorbPointer(
          absorbing: busy,
          child: image == null ? intro() : editor(),
        ),
      ),
    ),
  );
}
