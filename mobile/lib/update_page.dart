import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'updates.dart';

class UpdatePage extends StatefulWidget {
  final Future<ApkRelease?> Function() check;
  const UpdatePage({super.key, this.check = checkUpdates});

  @override
  State<UpdatePage> createState() => _UpdatePageState();
}

class _UpdatePageState extends State<UpdatePage> {
  static const _channel = MethodChannel('app.luckbunny/updates');
  String? installed;
  int? buildCode;
  ApkRelease? latest;
  bool checking = false, installing = false;
  String? error, notice;

  bool get busy => checking || installing;

  @override
  void initState() {
    super.initState();
    check();
  }

  Future<void> check() async {
    if (busy) return;
    setState(() {
      checking = true;
      error = notice = null;
      latest = null;
    });
    try {
      final info = await _channel.invokeMapMethod<String, dynamic>('info');
      final version = info?['version'], code = info?['code'];
      if (version is! String || code is! int || code < 1)
        throw const FormatException();
      versionOrder(version);
      if (!mounted) return;
      setState(() {
        installed = version;
        buildCode = code;
      });
      final available = await widget.check();
      if (!mounted) return;
      latest = available;
      notice = available == null
          ? '공개된 업데이트가 없습니다.'
          : versionOrder(available.version) > versionOrder(version)
          ? '새 버전을 설치할 수 있습니다.'
          : '최신 버전을 사용 중입니다.';
    } on UpdateFailure catch (e) {
      error = e.message;
    } on PlatformException {
      error = '설치된 앱 버전을 확인할 수 없습니다.';
    } on MissingPluginException {
      error = 'Android 앱에서 업데이트를 확인하세요.';
    } catch (_) {
      error = '업데이트를 확인하지 못했습니다. 연결 상태를 확인한 뒤 다시 시도하세요.';
    } finally {
      if (mounted) setState(() => checking = false);
    }
  }

  bool get canInstall =>
      installed != null &&
      latest != null &&
      versionOrder(latest!.version) > versionOrder(installed!);

  Future<void> install() async {
    if (busy || !canInstall) return;
    final release = latest!;
    setState(() {
      installing = true;
      error = notice = null;
    });
    try {
      // Kotlin reconstructs the only allowed URL and verifies the actual APK.
      final outcome = await _channel.invokeMethod<String>('install', {
        'version': release.version,
        'sha256': release.sha256,
        'size': release.size,
      });
      notice = switch (outcome) {
        'permission' => '이 앱의 설치 권한을 허용한 뒤 업데이트 설치를 다시 누르세요.',
        'installer' => 'Android 설치 화면에서 확인하세요. 취소했다면 다시 설치할 수 있습니다.',
        _ => throw const FormatException(),
      };
    } on PlatformException catch (e) {
      error = switch (e.code) {
        'busy' => '이미 설치 파일을 준비하고 있습니다.',
        'permission' => '이 앱의 설치 권한을 확인하고 다시 시도하세요.',
        'installer' => 'Android 설치 화면을 열 수 없습니다. 기기 설정을 확인하세요.',
        'download' => '설치 파일을 내려받지 못했습니다. 연결 상태를 확인한 뒤 다시 시도하세요.',
        'version' => '현재 버전보다 높은 업데이트만 설치할 수 있습니다.',
        'signer' => '현재 앱과 서명이 달라 설치를 중단했습니다.',
        'digest' ||
        'package' ||
        'invalid' => '설치 파일 검증에 실패했습니다. 업데이트를 다시 확인하세요.',
        _ => '설치 파일을 준비하지 못했습니다. 잠시 후 다시 시도하세요.',
      };
    } catch (_) {
      error = '설치 파일을 준비하지 못했습니다. 잠시 후 다시 시도하세요.';
    } finally {
      if (mounted) setState(() => installing = false);
    }
  }

  Widget row(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 10),
    child: Row(
      children: [
        Expanded(child: Text(label)),
        Flexible(
          child: Text(
            value,
            textAlign: TextAlign.end,
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: !installing,
      child: Scaffold(
        appBar: AppBar(title: const Text('앱 업데이트')),
        body: SafeArea(
          child: Align(
            alignment: Alignment.topCenter,
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 460),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Image.asset('assets/bunny.png', height: 72),
                    const SizedBox(height: 8),
                    Text(
                      'Luck Bunny+',
                      textAlign: TextAlign.center,
                      style: theme.textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                    const SizedBox(height: 20),
                    Material(
                      color: theme.colorScheme.surface,
                      borderRadius: BorderRadius.circular(20),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 18,
                          vertical: 8,
                        ),
                        child: Column(
                          children: [
                            row(
                              '설치된 버전',
                              installed == null
                                  ? '—'
                                  : '$installed ($buildCode)',
                            ),
                            const Divider(height: 1),
                            row('최신 버전', latest?.version ?? '—'),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 18),
                    if (busy)
                      const Padding(
                        padding: EdgeInsets.only(bottom: 12),
                        child: LinearProgressIndicator(),
                      ),
                    Semantics(
                      liveRegion: true,
                      child: Text(
                        checking
                            ? '업데이트를 확인하고 있습니다.'
                            : installing
                            ? '설치 파일을 내려받아 검증하고 있습니다.'
                            : error ?? notice ?? '',
                        textAlign: TextAlign.center,
                        style: theme.textTheme.titleSmall?.copyWith(
                          color: error != null
                              ? theme.colorScheme.error
                              : theme.colorScheme.primary,
                        ),
                      ),
                    ),
                    const SizedBox(height: 14),
                    if (canInstall) ...[
                      FilledButton.icon(
                        onPressed: busy ? null : install,
                        icon: const Icon(Icons.system_update),
                        label: const Text('업데이트 설치'),
                      ),
                      const SizedBox(height: 6),
                    ],
                    OutlinedButton(
                      onPressed: busy ? null : check,
                      child: const Text('다시 확인'),
                    ),
                    const SizedBox(height: 18),
                    const Text(
                      '설치 전 작성 중인 답변을 저장하세요. 설치 파일을 검증한 후 Android 화면에서 직접 설치를 확인해야 합니다.',
                    ),
                    const SizedBox(height: 8),
                    Text(
                      '버전 확인은 이 화면을 열거나 다시 확인할 때만 진행합니다. 앱 로그인 정보는 GitHub에 보내지 않습니다.',
                      style: theme.textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
