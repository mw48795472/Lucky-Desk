import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/updates.dart';

const hash = '123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef0';
const filename = 'Luck-Bunny-0.5.0.apk';
const url =
    'https://github.com/mw48795472/Lucky-Desk/releases/download/android-v0.5.0/$filename';

Map<String, dynamic> release(
  String version, {
  Map<String, Object?> overrides = const {},
}) => {
  'tag_name': 'android-v$version',
  'prerelease': true,
  'draft': false,
  'assets': [
    {
      'name': 'Luck-Bunny-$version.apk',
      'state': 'uploaded',
      'size': 45123456,
      'digest': 'sha256:$hash',
      'browser_download_url': url.replaceAll('0.5.0', version),
      ...overrides,
    },
  ],
};

class _Headers extends Fake implements HttpHeaders {
  final values = <String, Object>{};
  @override
  void set(String name, Object value, {bool preserveHeaderCase = false}) =>
      values[name] = value;
}

class _Response extends Stream<List<int>> implements HttpClientResponse {
  @override
  final int statusCode;
  _Response(this.statusCode);
  @override
  StreamSubscription<List<int>> listen(
    void Function(List<int>)? onData, {
    Function? onError,
    void Function()? onDone,
    bool? cancelOnError,
  }) => Stream.value(utf8.encode(jsonEncode([release('0.5.0')]))).listen(
    onData,
    onDone: onDone,
    onError: onError,
    cancelOnError: cancelOnError,
  );
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Request extends Fake implements HttpClientRequest {
  @override
  bool followRedirects = true;
  @override
  final _Headers headers = _Headers();
  int status = 200;
  @override
  Future<HttpClientResponse> close() async => _Response(status);
}

class _Client extends Fake implements HttpClient {
  @override
  Duration? connectionTimeout;
  @override
  String? userAgent;
  final request = _Request();
  final urls = <Uri>[];
  bool closed = false;

  @override
  Future<HttpClientRequest> getUrl(Uri url) async {
    urls.add(url);
    return request;
  }

  @override
  void close({bool force = false}) {
    closed = true;
  }
}

void main() {
  test('uses the largest numeric Android tag, including prereleases', () {
    final apk = latestApk([
      release('0.5.9'),
      release('0.5.11'),
      release('0.5.10'),
      {...release('1.0.0'), 'draft': true},
      release('0.4.99'),
      {...release('5.4.1'), 'tag_name': 'v5.4.1'},
      {...release('5.4.1'), 'draft': null},
    ]);
    expect(apk?.version, '0.5.11');
    expect(apk?.sha256, hash);
    expect(apk?.size, 45123456);
    expect(versionOrder('1.0.0'), greaterThan(versionOrder('0.99999.99999')));
    expect(versionOrder('0.5.0'), greaterThan(versionOrder('0.4.99')));
  });

  test('old channel and invalid tags never install', () {
    expect(latestApk([release('0.4.5'), release('0.4.99')]), isNull);
    for (final invalid in [
      '00.5.0',
      '0.05.0',
      '0.5.00',
      '0.5.2-alpha',
      '1.0',
      '1.0.0+12',
      '100000.0.0',
      '0.6.1?bad',
    ]) {
      expect(latestApk([release(invalid)]), isNull);
      expect(() => versionOrder(invalid), throwsFormatException);
    }
  });

  test(
    'rejects mismatched URLs, unverified assets, ambiguous names and unsupported sizes',
    () {
      for (final bad in <Map<String, Object?>>[
        {'name': '../$filename'},
        {'state': 'open'},
        {'size': -1},
        {'size': 0},
        {'size': 1.5},
        {'size': 104857601},
        {'digest': null},
        {'digest': 'sha1:$hash'},
        {'digest': 'sha256:${hash.toUpperCase()}'},
        {'digest': 'sha256:${hash}d'},
        for (final location in [
          '$url?redirect=1',
          '$url#redirect',
          url.replaceFirst('https', 'http'),
          url.replaceFirst('github.com', 'github.com.evil'),
          url.replaceFirst('github.com', 'github.com@evil.org'),
          url.replaceFirst('/android-v0.5.0/', '/android-v0.6.0/'),
        ])
          {'browser_download_url': location},
      ]) {
        expect(
          () => latestApk([release('0.5.0', overrides: bad)]),
          throwsA(isA<UpdateFailure>()),
          reason: bad.toString(),
        );
      }
      final duplicate = release('0.5.0');
      final assets = duplicate['assets'] as List;
      assets.add(assets.first);
      expect(() => latestApk([duplicate]), throwsA(isA<UpdateFailure>()));
      expect(() => latestApk({'error': 'unexpected'}), throwsFormatException);
    },
  );

  test(
    'anonymous API calls refuse redirects, handle throttling and close the isolated client',
    () async {
      for (final status in [200, 302, 403, 429, 500]) {
        final client = _Client();
        client.request.status = status;
        final result = HttpOverrides.runZoned(
          checkUpdates,
          createHttpClient: (_) => client,
        );
        if (status == 200) {
          expect((await result)?.version, '0.5.0');
        } else {
          await expectLater(result, throwsA(isA<UpdateFailure>()));
        }
        expect(client.closed, isTrue);
        expect(client.request.followRedirects, isFalse);
        expect(client.request.headers.values, {
          'accept': 'application/vnd.github+json',
        });
        expect(
          client.urls.single.toString(),
          'https://api.github.com/repos/mw48795472/Lucky-Desk/releases?per_page=30',
        );
      }
    },
  );
}
