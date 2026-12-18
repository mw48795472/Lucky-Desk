import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'survey.dart';

/// Keep the editor and the browser mounted when rotating or switching tabs.
/// Only a canonical, query-free address crosses into the preview WebView.
class SurveyWorkspace extends StatefulWidget {
  final Widget editor;
  final String address;
  final void Function(String address) openExternal;

  const SurveyWorkspace({
    super.key,
    required this.editor,
    required this.address,
    required this.openExternal,
  });

  @override
  State<SurveyWorkspace> createState() => _SurveyWorkspaceState();
}

class _SurveyWorkspaceState extends State<SurveyWorkspace> {
  bool showForm = false;

  @override
  void didUpdateWidget(SurveyWorkspace oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.address != oldWidget.address) showForm = false;
  }

  @override
  Widget build(BuildContext context) {
    final address = widget.address;
    final valid = formAddress(address, short: false) == address;
    return LayoutBuilder(
      builder: (context, bounds) {
        final split = bounds.maxWidth >= 760;
        final divider = split
            ? (bounds.maxWidth * .47).clamp(368, 600).toDouble()
            : 0.0;
        final original = split || showForm;
        final draft = split || !showForm;
        return Column(
          children: [
            if (!split)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                child: SegmentedButton<bool>(
                  expandedInsets: EdgeInsets.zero,
                  showSelectedIcon: false,
                  segments: [
                    const ButtonSegment(
                      value: false,
                      icon: Icon(Icons.edit_note),
                      label: Text('초안'),
                    ),
                    ButtonSegment(
                      value: true,
                      enabled: valid,
                      icon: const Icon(Icons.article_outlined),
                      label: const Text('설문 원본'),
                    ),
                  ],
                  selected: {showForm},
                  onSelectionChanged: (choice) {
                    FocusScope.of(context).unfocus();
                    setState(() => showForm = choice.single);
                  },
                ),
              ),
            Expanded(
              key: const ValueKey('survey-panels'),
              child: Stack(
                children: [
                  Positioned(
                    left: 0,
                    top: 0,
                    bottom: 0,
                    right: split ? bounds.maxWidth - divider : 0,
                    child: Offstage(
                      offstage: !draft,
                      child: ExcludeFocus(
                        excluding: !draft,
                        child: widget.editor,
                      ),
                    ),
                  ),
                  Positioned(
                    left: divider,
                    right: 0,
                    top: 0,
                    bottom: 0,
                    child: Offstage(
                      offstage: !original,
                      child: ExcludeFocus(
                        excluding: !original,
                        child: Material(
                          color: Colors.white,
                          child: valid
                              ? _FormPane(
                                  key: ValueKey(address),
                                  address: address,
                                  visible: original,
                                  openExternal: () =>
                                      widget.openExternal(address),
                                )
                              : const _EmptyPreview(),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        );
      },
    );
  }
}

class _EmptyPreview extends StatelessWidget {
  const _EmptyPreview();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.article_outlined,
              color: theme.colorScheme.primary,
              size: 36,
            ),
            const SizedBox(height: 12),
            Text('설문 원본', style: theme.textTheme.titleMedium),
            const SizedBox(height: 6),
            const Text(
              '왼쪽에서 문항을 불러오면 여기에\n구글폼이나 네이버폼이 열립니다.',
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}

class _FormPane extends StatefulWidget {
  final String address;
  final bool visible;
  final VoidCallback openExternal;
  const _FormPane({
    super.key,
    required this.address,
    required this.visible,
    required this.openExternal,
  });
  @override
  State<_FormPane> createState() => _FormPaneState();
}

class _FormPaneState extends State<_FormPane> {
  // On phones, defer network access until the original tab is first shown.
  late bool visited = widget.visible;

  @override
  void didUpdateWidget(_FormPane oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.visible) visited = true;
  }

  @override
  Widget build(BuildContext context) {
    if (!visited) return const SizedBox.shrink();
    final host = Uri.parse(widget.address).host;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.only(left: 16, right: 6),
          child: Row(
            children: [
              if (MediaQuery.sizeOf(context).width >= 760) ...[
                Text('설문 원본', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(width: 10),
              ],
              const Icon(Icons.lock_outline, size: 16),
              const SizedBox(width: 6),
              Expanded(child: Text(host, overflow: TextOverflow.ellipsis)),
              TextButton.icon(
                onPressed: widget.openExternal,
                icon: const Icon(Icons.open_in_new, size: 18),
                label: const Text('브라우저로 열기'),
              ),
            ],
          ),
        ),
        const Divider(height: 1),
        Expanded(
          child: Platform.isAndroid
              ? AndroidView(
                  viewType: 'app.luckbunny/form-preview',
                  creationParams: widget.address,
                  creationParamsCodec: const StandardMessageCodec(),
                  gestureRecognizers: {
                    Factory<OneSequenceGestureRecognizer>(
                      EagerGestureRecognizer.new,
                    ),
                  },
                )
              : const Center(child: Text('브라우저에서 설문을 열어 주세요.')),
        ),
      ],
    );
  }
}
