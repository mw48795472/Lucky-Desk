import 'dart:async';
import 'dart:convert';
import 'dart:io';

typedef Json = Map<String, dynamic>;
const origin = 'https://lucky-desk.vercel.app';

/// Public pages that work without the app or an account.
const policySite = 'https://mw48795472.github.io/Lucky-Desk';
const privacyUrl = '$policySite/privacy.html';
const deletionUrl = '$policySite/delete-account.html';
const states = {'open': '미응모', 'entered': '응모 완료', 'won': '당첨', 'lost': '미당첨'};

class CloudError implements Exception {
  final String message;
  final int status;
  const CloudError(this.message, [this.status = 0]);
  @override
  String toString() => message;
}

/// Registration succeeded, but its account could not be safely loaded.
class RegisteredWithoutSession extends CloudError {
  const RegisteredWithoutSession()
    : super('가입이 완료됐습니다. 다시 로그인한 뒤 내 정보를 확인하세요.');
}

class Snapshot {
  final String account;
  final Json? pcAgent;
  final Json? pcLinks;

  /// The server marks only the owner's account as an admin.
  final bool admin;

  /// The owner's account holds the collector, so it cannot delete itself.
  final bool owner;
  bool get hasPcAgent => pcAgent != null;
  final Object version;
  final List<Json> events;

  /// The server's date (YYYY-MM-DD), used for deadlines and win estimates.
  final String today;
  Snapshot(Json data)
    : account = data['account'] as String? ?? '',
      pcAgent = data['member'] == false && data['agent'] is Map
          ? Json.from(data['agent'] as Map)
          : null,
      admin = data['admin'] == true,
      owner = data['member'] == false,
      pcLinks = data['pcLinks'] is Map
          ? Json.from(data['pcLinks'] as Map)
          : null,
      version = data['status']['version'] as Object,
      events = (data['events'] as List).cast<Json>(),
      today = data['today'] is String && (data['today'] as String).length == 10
          ? data['today'] as String
          : DateTime.now().toIso8601String().substring(0, 10);
  String get key => account.isEmpty ? '@email' : account;

  bool get pcConnected => pcLinks?['connected'] == true;
  Iterable<Json> get pcJobs {
    final jobs = pcLinks?['jobs'];
    return jobs is List ? jobs.whereType<Json>() : const [];
  }

  Json? eventById(String id) => events.where((e) => e['id'] == id).singleOrNull;
  Json? jobFor(String id) => pcJobs.where((job) => job['id'] == id).firstOrNull;

  String get displayName =>
      account.isEmpty || RegExp(r'^em[a-f0-9]{30}$').hasMatch(account)
      ? '내 계정'
      : account;
}

typedef Transport =
    Future<Json> Function(String op, Json body, String? account);

class Session {
  final _cookies = <String, String>{};
  int _session = 0;

  /// Called with the new cookies whenever the server changes them.
  void Function(Map<String, String> cookies)? onCookies;
  Map<String, String> get cookies => Map.of(_cookies);
  void clear() {
    _session++;
    _cookies.clear();
  }

  /// Starts a new session from a kept login.
  void restore(Map<String, String> saved) {
    clear();
    _cookies.addAll(saved);
  }

  Future<Json> send(String op, Json body, String? account) async {
    final session = _session;
    final aiRequest =
        (op == 'survey' || op == 'comment') && body['action'] == 'draft' ||
        op == 'survey' && body['action'] == 'analyzeEvent';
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
        if (session != _session) throw const CloudError('계정이 바뀌었습니다.');
        if (response.statusCode == 401) {
          if (op != 'mail-options') clear();
          throw const CloudError('로그인 정보 또는 세션을 확인해 주세요.', 401);
        }
        final result = jsonDecode(content) as Json;
        if (response.statusCode != 200 || result['error'] != null) {
          throw CloudError(
            result['error']?.toString() ?? '서버 응답을 확인해 주세요.',
            response.statusCode,
          );
        }
        // A delayed feature check must not overwrite a newer login session.
        if (op == 'mail-options') return result;
        for (final c in response.cookies) {
          if (c.value.isEmpty || c.maxAge == 0) {
            _cookies.remove(c.name);
          } else {
            _cookies[c.name] = c.value;
          }
        }
        if (response.cookies.isNotEmpty) onCookies?.call(Map.of(_cookies));
        return result;
      }

      return await perform().timeout(Duration(seconds: aiRequest ? 75 : 35));
    } on TimeoutException {
      throw CloudError(
        aiRequest
            ? 'AI 응답 시간이 초과됐습니다. 잠시 후 다시 시도하세요.'
            : '응답 시간이 초과됐습니다. 연결을 확인한 뒤 다시 시도하세요.',
      );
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
    final id = user.trim().toLowerCase();
    if (id.isEmpty || password.isEmpty) {
      throw const CloudError('아이디 또는 이메일과 비밀번호를 입력하세요.');
    }
    final email = id.contains('@');
    await send(email ? 'password-login' : 'sign-in', {
      if (email) 'email': _address(id) else 'username': id,
      'password': password,
    }, null);
    return load();
  }

  String _identifier(String value) {
    final id = value.trim().toLowerCase();
    if (id.contains('@')) {
      if (id.length > 254 || !RegExp(r'^[!-~]+$').hasMatch(id)) {
        throw const CloudError('이메일 주소를 확인하세요.');
      }
      return _address(id);
    }
    if (!RegExp(r'^[a-z0-9][a-z0-9_.-]{3,31}$').hasMatch(id)) {
      throw const CloudError(
        '아이디는 영문이나 숫자로 시작하는 4~32자로 입력하세요. 마침표, 밑줄, 하이픈도 사용할 수 있어요.',
      );
    }
    return id;
  }

  Future<Snapshot> register(
    String user,
    String password,
    String confirm,
  ) async {
    final id = _identifier(user);
    _checkPassword(password, confirm);
    // Initialize the signup cookie without attaching any prior owner's data.
    await send('signup-info', {}, null);
    final receipt = await send('register', {
      'username': id,
      'password': password,
      'confirm': confirm,
      'attach': false,
    }, null);
    try {
      final account = await load();
      final registered = receipt['registeredAccount'];
      if (registered != null && registered != account.key ||
          account.account.isEmpty ||
          !id.contains('@') && id != account.key ||
          id.contains('@') &&
              !RegExp(r'^em[0-9a-f]{30}$').hasMatch(account.key)) {
        throw const RegisteredWithoutSession();
      }
      return account;
    } catch (_) {
      // The account already exists. Do not invite the user to sign up again.
      throw const RegisteredWithoutSession();
    }
  }

  String _address(String email) {
    final address = email.trim();
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(address)) {
      throw const CloudError('올바른 이메일 주소를 입력하세요.');
    }
    return address;
  }

  Future<void> requestRecoveryEmail(String email) async {
    await send('login', {'email': _address(email).toLowerCase()}, null);
  }

  Future<bool> hasRecoveryMail(Snapshot? account) async {
    try {
      return (await send('mail-options', {}, account?.key))['enabled'] == true;
    } on Exception {
      return false;
    }
  }

  Future<void> _mail(String op, Json body, [Snapshot? account]) async {
    if (account != null && (body['current'] as String).isEmpty) {
      throw const CloudError('현재 비밀번호를 입력하세요.');
    }
    final result = await send(op, body, account?.key);
    if (result['ok'] != true) throw const CloudError('이메일 요청을 처리하지 못했습니다.');
  }

  String _otp(String value) {
    if (!RegExp(r'^[0-9]{8}$').hasMatch(value.trim())) {
      throw const CloudError('메일로 받은 8자리 숫자를 입력하세요.');
    }
    return value.trim();
  }

  Future<void> bindMail(
    Snapshot account,
    String current,
    String email, {
    String? otp,
  }) => _mail(otp == null ? 'mail-bind' : 'mail-confirm', {
    'current': current,
    'email': _address(email),
    if (otp != null) 'otp': _otp(otp),
  }, account);

  /// Deletes the signed-in member and everything saved for it.
  Future<void> deleteAccount(Snapshot account, String current) async {
    if (current.isEmpty) throw const CloudError('현재 비밀번호를 입력하세요.');
    final result = await send('delete-account', {
      'current': current,
      'confirm': account.account,
    }, account.key);
    if (result['ok'] != true) throw const CloudError('계정을 삭제하지 못했습니다.');
  }

  Future<void> removeMail(Snapshot account, String current) =>
      _mail('mail-remove', {'current': current}, account);

  Future<void> requestOtp(String username, String email) async {
    final id = _identifier(username);
    await _mail('mail-reset', {'username': id, 'email': _address(email)});
  }

  Future<void> recoverWithOtp(
    String id,
    String otp,
    String password,
    String confirm,
  ) {
    return recover(id, _otp(otp), password, confirm);
  }

  void _checkPassword(String password, String confirm) {
    final length = password.runes.length;
    if (password.trim().isEmpty || length < 8 || length > 256) {
      throw const CloudError('비밀번호는 8~256자로 입력하세요. 공백만 사용할 수는 없어요.');
    }
    if (password != confirm) {
      throw const CloudError('비밀번호가 일치하지 않습니다.');
    }
  }

  Future<void> recover(
    String username,
    String code,
    String password,
    String confirm,
  ) async {
    final id = _identifier(username);
    if (code.trim().isEmpty) throw const CloudError('복구 코드를 입력하세요.');
    _checkPassword(password, confirm);
    final result = await send('recover', {
      'username': id,
      'code': code.trim(),
      'password': password,
      'confirm': confirm,
    }, null);
    if (result['ok'] != true) throw const CloudError('계정 복구를 확인할 수 없습니다.');
  }

  /// A one-time link that opens the web app signed in as this account.
  /// The code is in the fragment, expires in 60 seconds and works once.
  Future<String> webHandoff(Snapshot account) async {
    final result = await send('web-handoff', {'action': 'issue'}, account.key);
    final code = result['code'];
    if (code is! String || !RegExp(r'^[A-Za-z0-9_-]{43}$').hasMatch(code)) {
      throw const CloudError('웹 연결 코드를 받지 못했습니다.');
    }
    return '$origin/handoff#code=$code';
  }

  Future<String> issueCode(Snapshot account, String current) async {
    if (current.isEmpty) throw const CloudError('현재 비밀번호를 입력하세요.');
    final result = await send('recovery-code', {
      'current': current,
    }, account.key);
    final code = result['code'];
    if (code is! String || code.trim().isEmpty) {
      throw const CloudError('복구 코드를 발급받지 못했습니다.');
    }
    return code;
  }

  Future<void> changePassword(
    Snapshot account,
    String current,
    String password,
    String confirm,
  ) async {
    if (current.isEmpty) throw const CloudError('현재 비밀번호를 입력하세요.');
    _checkPassword(password, confirm);
    await send('set-password', {
      'current': current,
      'password': password,
      'confirm': confirm,
    }, account.key);
  }

  /// Asks the account's event search, the same request the web home uses.
  Future<List<String>> search(Snapshot base, String question) async {
    final result = await send('search', {'question': question}, base.key);
    final ids = result['ids'];
    return ids is List ? [for (final id in ids) id.toString()] : const [];
  }

  Future<Snapshot> load([Snapshot? previous]) async {
    final next = Snapshot(await send('data', {}, previous?.key));
    if (previous != null && previous.key != next.key) {
      throw const CloudError('로그인 계정이 변경되었습니다.', 401);
    }
    return next;
  }

  Future<Json> survey(
    Snapshot base,
    String id,
    String action, [
    Json fields = const {},
  ]) => send('survey', {...fields, 'id': id, 'action': action}, base.key);

  /// Owner-only member and collector management. The server checks the role.
  Future<Json> admin(Snapshot base, String action, [Json fields = const {}]) =>
      send('admin', {...fields, 'action': action}, base.key);

  Future<void> mark(Snapshot base, String id, Json fields) async {
    await send('mark', {
      ...fields,
      'id': id,
      'version': base.version,
    }, base.key);
  }
}
