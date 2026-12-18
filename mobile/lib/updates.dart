import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

const _repository = 'mw48795472/Lucky-Desk';
const _limit = 100 * 1024 * 1024;
final _version = RegExp(
  r'^(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}$',
);
final _digest = RegExp(r'^sha256:([a-f0-9]{64})$');

/// Three decimal components, ordered numerically. The native installer also
/// enforces the Android version code, package identity and signer.
int versionOrder(String version) {
  if (!_version.hasMatch(version)) throw const FormatException();
  return version
      .split('.')
      .fold<int>(0, (value, part) => value * 100000 + int.parse(part));
}

class ApkRelease {
  final String version, sha256;
  final int size;
  const ApkRelease({
    required this.version,
    required this.sha256,
    required this.size,
  });
}

class UpdateFailure implements Exception {
  final String message;
  const UpdateFailure(this.message);
}

/// Only public release metadata for this app's signed channel is usable.
/// Personal APK releases may be marked prerelease, never draft.
ApkRelease? latestApk(Object? payload) {
  if (payload is! List) throw const FormatException();
  ApkRelease? latest;
  bool signedChannel = false;
  for (final row in payload) {
    if (row is! Map || row['draft'] != false) continue;
    final tag = row['tag_name'];
    if (tag is! String || !tag.startsWith('android-v')) continue;
    final version = tag.substring('android-v'.length);
    if (!_version.hasMatch(version) ||
        versionOrder(version) < versionOrder('0.5.0'))
      continue;
    signedChannel = true;
    final assets = row['assets'];
    if (assets is! List) continue;
    final name = 'Luck-Bunny-$version.apk';
    final asset = assets
        .whereType<Map>()
        .where((a) => a['name'] == name)
        .singleOrNull;
    final url = 'https://github.com/$_repository/releases/download/$tag/$name';
    if (asset == null ||
        asset['state'] != 'uploaded' ||
        asset['browser_download_url'] != url)
      continue;
    final size = asset['size'], digest = asset['digest'];
    if (size is! int || size < 1 || size > _limit || digest is! String)
      continue;
    final match = _digest.firstMatch(digest);
    if (match == null) continue;
    if (latest == null ||
        versionOrder(version) > versionOrder(latest.version)) {
      latest = ApkRelease(version: version, sha256: match[1]!, size: size);
    }
  }
  if (signedChannel && latest == null) {
    throw const UpdateFailure('공개된 설치 파일을 검증할 수 없습니다. 잠시 후 다시 확인하세요.');
  }
  return latest;
}

/// A short-lived unauthenticated client. No app session, cookies, release
/// bodies or device identifiers are used. Reject every API redirect.
Future<ApkRelease?> checkUpdates() async {
  final client = HttpClient()
    ..userAgent = 'Luck-Bunny-Android'
    ..connectionTimeout = const Duration(seconds: 8);
  Future<ApkRelease?> fetch() async {
    final request = await client.getUrl(
      Uri.https('api.github.com', '/repos/$_repository/releases', {
        'per_page': '30',
      }),
    );
    request.followRedirects = false;
    request.headers.set(
      HttpHeaders.acceptHeader,
      'application/vnd.github+json',
    );
    final response = await request.close();
    if (response.statusCode == 403 || response.statusCode == 429) {
      throw const UpdateFailure('GitHub 요청이 제한되었습니다. 잠시 후 다시 확인하세요.');
    }
    if (response.statusCode != 200)
      throw const UpdateFailure('GitHub에서 업데이트 목록을 가져오지 못했습니다.');
    const limit = 4 * 1024 * 1024;
    final bytes = BytesBuilder(copy: false);
    await for (final part in response) {
      if (bytes.length + part.length > limit) throw const FormatException();
      bytes.add(part);
    }
    return latestApk(jsonDecode(utf8.decode(bytes.takeBytes())));
  }

  try {
    return await fetch().timeout(const Duration(seconds: 18));
  } finally {
    client.close(force: true);
  }
}
