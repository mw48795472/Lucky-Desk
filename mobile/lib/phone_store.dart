import 'dart:convert';

import 'package:flutter/services.dart';

import 'cloud.dart' show Json;

/// What stays on this phone only: the kept login session, encrypted with a
/// key held by the Android Keystore, applicant counts for win estimates and
/// the accounts the person said they follow. The password is never stored.
class PhoneStore {
  static const _channel = MethodChannel('app.luckbunny/store');
  const PhoneStore();

  Future<T?> _call<T>(String method, [Map<String, Object?>? args]) async {
    try {
      return await _channel.invokeMethod<T>(method, args);
    } on Exception {
      return null;
    }
  }

  Future<bool> canKeepLogin() async => await _call<bool>('supported') ?? false;

  Future<bool> keepLogin() async =>
      await _call<String>('get', {'key': 'keepLogin'}) == 'true';

  Future<void> setKeepLogin(bool keep) =>
      _call('set', {'key': 'keepLogin', 'value': keep ? 'true' : null});

  Future<Map<String, String>?> readLogin() async {
    final text = await _call<String>('readLogin');
    if (text == null) return null;
    try {
      final value = jsonDecode(text);
      if (value is! Map) return null;
      return {
        for (final MapEntry(:key, :value) in value.entries)
          if (key is String && value is String) key: value,
      };
    } on FormatException {
      return null;
    }
  }

  Future<void> saveLogin(Map<String, String> cookies) =>
      _call('saveLogin', {'value': jsonEncode(cookies)});

  Future<void> clearLogin() => _call('clearLogin');

  Future<Map<String, Json>> counts(String account) async {
    try {
      final all = jsonDecode(
        await _call<String>('get', {'key': 'counts'}) ?? '{}',
      );
      final mine = all is Map ? all[account] : null;
      if (mine is! Map) return {};
      return {
        for (final MapEntry(:key, :value) in mine.entries)
          if (key is String && value is Map) key: Json.from(value),
      };
    } on FormatException {
      return {};
    }
  }

  Future<void> saveCounts(String account, Map<String, Json> counts) async {
    Object? all;
    try {
      all = jsonDecode(await _call<String>('get', {'key': 'counts'}) ?? '{}');
    } on FormatException {
      all = null;
    }
    final next = all is Map ? Json.from(all) : <String, dynamic>{};
    if (counts.isEmpty) {
      next.remove(account);
    } else {
      next[account] = counts;
    }
    await _call('set', {
      'key': 'counts',
      'value': next.isEmpty ? null : jsonEncode(next),
    });
  }

  /// Follow targets ("instagram:brand") this account marked as followed.
  Future<Set<String>> follows(String account) async {
    try {
      final all = jsonDecode(
        await _call<String>('get', {'key': 'follows'}) ?? '{}',
      );
      final mine = all is Map ? all[account] : null;
      return mine is List ? mine.whereType<String>().toSet() : {};
    } on FormatException {
      return {};
    }
  }

  Future<void> saveFollows(String account, Set<String> follows) async {
    Object? all;
    try {
      all = jsonDecode(await _call<String>('get', {'key': 'follows'}) ?? '{}');
    } on FormatException {
      all = null;
    }
    final next = all is Map ? Json.from(all) : <String, dynamic>{};
    if (follows.isEmpty) {
      next.remove(account);
    } else {
      // Keep the most recent 2,000 so the stored text stays small.
      final list = follows.toList();
      next[account] = list.sublist(list.length > 2000 ? list.length - 2000 : 0);
    }
    await _call('set', {
      'key': 'follows',
      'value': next.isEmpty ? null : jsonEncode(next),
    });
  }
}
