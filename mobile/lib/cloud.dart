import 'dart:async';
import 'dart:convert';
import 'dart:io';

typedef Json = Map<String, dynamic>;
const origin = 'https://lucky-desk.vercel.app';
const states = {'open': '미응모', 'entered': '응모 완료', 'won': '당첨', 'lost': '미당첨'};

class CloudError implements Exception {
  final String message;
  final int status;
  const CloudError(this.message, [this.status = 0]);
  @override
  String toString() => message;
}

class Snapshot {
  final String account;
  final Object version;
  final List<Json> events;
  Snapshot(Json data)
    : account = data['account'] as String? ?? '',
      version = data['status']['version'] as Object,
      events = (data['events'] as List).cast<Json>();
  String get key => account.isEmpty ? '@email' : account;
}

typedef Transport =
    Future<Json> Function(String op, Json body, String? account);

class Session {
  final _cookies = <String, String>{};
  void clear() => _cookies.clear();

  Future<Json> send(String op, Json body, String? account) async {
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 10);
    try {
      Future<Json> perform() async {
        final request = await client.postUrl(
          Uri.parse('$origin/api/cloud?op=$op'),
        );
        request.followRedirects = false;
        request.headers.contentType = ContentType.json;
        request.headers.set('Origin', origin);
        if (account != null) request.headers.set('X-Lucky-Account', account);
        _cookies.forEach(
          (name, value) => request.cookies.add(Cookie(name, value)),
        );
        final bytes = utf8.encode(jsonEncode(body));
        request.contentLength = bytes.length;
        request.add(bytes);
        final response = await request.close();
        final content = await response.transform(utf8.decoder).join();
        if (response.statusCode == 401) {
          clear();
          throw const CloudError('로그인 정보 또는 세션을 확인해 주세요.', 401);
        }
        final result = jsonDecode(content) as Json;
        if (response.statusCode != 200 || result['error'] != null) {
          throw CloudError(
            result['error']?.toString() ?? '서버 응답을 확인해 주세요.',
            response.statusCode,
          );
        }
        for (final c in response.cookies) {
          if (c.value.isEmpty || c.maxAge == 0) {
            _cookies.remove(c.name);
          } else {
            _cookies[c.name] = c.value;
          }
        }
        return result;
      }

      return await perform().timeout(const Duration(seconds: 35));
    } on CloudError {
      rethrow;
    } catch (_) {
      throw const CloudError('연결을 확인하고 새로고침해 주세요.');
    } finally {
      client.close(force: true);
    }
  }
}

class Cloud {
  final Transport send;
  Cloud(this.send);
  Future<Snapshot> login(String user, String password) async {
    final id = user.trim();
    final email = id.contains('@');
    await send(email ? 'password-login' : 'sign-in', {
      if (email) 'email': id else 'username': id,
      'password': password,
    }, null);
    return load();
  }

  Future<Snapshot> load([Snapshot? previous]) async {
    final next = Snapshot(await send('data', {}, previous?.key));
    if (previous != null && previous.key != next.key) {
      throw const CloudError('로그인 계정이 변경되었습니다.', 401);
    }
    return next;
  }

  Future<void> mark(Snapshot base, String id, Json fields) async {
    await send('mark', {
      ...fields,
      'id': id,
      'version': base.version,
    }, base.key);
  }
}
