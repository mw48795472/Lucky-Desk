import 'dart:math';

import 'cloud.dart' show Json;

/// The web's win insights (insights.js), so the app shows the same numbers.

const _recorded = {'won', 'lost', 'entered'};

String comma(int n) =>
    n.toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ',');

String percent(double? p) {
  if (p == null) return '—';
  if (p > 0 && p < .0001) return '0.01% 미만';
  if (p < 1 && p > .9999) return '99.99% 초과';
  var text = (100 * p).toStringAsFixed(p < .01 || p > .99 ? 2 : 1);
  if (text.contains('.')) text = text.replaceFirst(RegExp(r'\.?0+$'), '');
  return '$text%';
}

int? _whole(Object? v) => v is int
    ? v
    : v is double && v.isFinite && v == v.roundToDouble()
    ? v.toInt()
    : null;

/// Lottery odds from the winners and the applicants typed for this event.
double? chance(Json e) {
  final k = _whole(e['drawWinners'] ?? e['winners']);
  final n = _whole(e['applicants']);
  return k != null && n != null && k > 0 && k <= n && n <= 999999999
      ? k / n
      : null;
}

String _day(Json e) {
  final applied = (e['applied'] ?? '').toString();
  return applied.length > 10 ? applied.substring(0, 10) : applied;
}

String _normal(Object? s) =>
    (s ?? '').toString().toLowerCase().replaceAll(RegExp(r'\s+'), '');

String organizer(Json e) {
  final host = _normal(e['host']);
  if (host.isEmpty ||
      host == _normal(e['source']) ||
      const ['직접등록', '미정', '미상', '주최사미상', '알수없음', '기타', '-'].contains(host))
    return '';
  return host;
}

bool _eligible(Json e, String today) {
  final end = (e['end'] ?? '').toString();
  return e['state'] == 'entered' ||
      e['state'] == 'open' &&
          e['closed'] != true &&
          (end.isEmpty || end.compareTo(today) >= 0);
}

class History {
  int n = 0, won = 0, known = 0, applicants = 0, slots = 0;
  void add(Json e) {
    n++;
    if (e['state'] == 'won') won++;
    if (chance(e) != null) {
      known++;
      applicants += _whole(e['applicants'])!;
      slots += _whole(e['drawWinners'] ?? e['winners'])!;
    }
  }
}

class Estimate {
  final History? host;
  final History history;
  final String scope, kind;
  final double? direct, base, probability, factor, expected;
  const Estimate({
    required this.host,
    required this.history,
    required this.scope,
    required this.kind,
    this.direct,
    this.base,
    this.probability,
    this.factor,
    this.expected,
  });

  /// "내 예상 6.3%", or '' when there is too little to go on.
  String get label {
    if (probability == null) return '';
    final title = kind == '추첨 기준'
        ? '추첨'
        : kind == '기록만 반영'
        ? '기록 기반 예상'
        : '내 예상';
    return '$title ${percent(probability)}';
  }

  String get competition {
    final h = host;
    if (h == null || h.known == 0) return '인원 미등록';
    final ratio = (h.applicants / h.slots).toStringAsFixed(2);
    return '${ratio.replaceFirst(RegExp(r'\.?0+$'), '')} 대 1 (${comma(h.known)}건)';
  }

  String get record => history.n == 0
      ? '결과 확정 전'
      : '$scope ${comma(history.n)}건 중 ${comma(history.won)}건 당첨';

  String get note {
    if (probability == null) {
      return '이 행사의 응모자 수를 입력하거나, 지난 행사의 결과를 기록하면 계산돼요.';
    }
    if (factor != null) {
      return '${direct == null ? '주최사 과거 경쟁률' : '입력한 인원'}로 계산한 ${percent(base)}에 '
          '내 기록을 반영했어요. 보정 ${factor!.toStringAsFixed(2)}배.'
          '${history.n < 5 ? ' 확정 기록이 5건 미만이에요.' : ''}';
    }
    if (kind == '기록만 반영') {
      return '경쟁률 자료가 없어 내 당첨 기록만으로 추정했어요. 응모자 수를 입력하면 다시 계산해요.';
    }
    return base == 1 ? '당첨 인원과 응모자 수가 같아요.' : '내 기록이 없어 균등 추첨 확률만 보여줘요.';
  }
}

typedef Predict = Estimate? Function(Json event);

/// Built once per snapshot from decided results, like the web.
Predict estimates(List<Json> events, String today) {
  final hosts = <String, History>{}, methods = <String, History>{};
  final seen = <Object>{};
  final all = History();
  for (final e in events) {
    if (e['state'] != 'won' && e['state'] != 'lost') continue;
    if (_day(e).compareTo(today) > 0) continue;
    final id = e['id'];
    if (id != null && !seen.add(id)) continue;
    all.add(e);
    final host = organizer(e);
    if (host.isNotEmpty) hosts.putIfAbsent(host, History.new).add(e);
    final method = (e['method'] ?? '').toString();
    if (method.isNotEmpty && method != '기타') {
      methods.putIfAbsent(method, History.new).add(e);
    }
  }
  return (e) {
    if (!_eligible(e, today)) return null;
    final host = hosts[organizer(e)];
    final method = methods[(e['method'] ?? '').toString()];
    final history = host ?? method ?? all;
    final scope = host != null
        ? '같은 주최사'
        : method != null
        ? '같은 참여 방식'
        : '전체';
    final direct = chance(e);
    final pooled = host != null && host.known > 0
        ? host.slots / host.applicants
        : null;
    // A past all-winners event cannot guarantee a win in the next round.
    final base = direct ?? (pooled == 1 ? null : pooled);
    if (base == null) {
      final enough = history.n >= 5;
      return Estimate(
        host: host,
        history: history,
        scope: scope,
        direct: direct,
        kind: enough ? '기록만 반영' : '자료 부족',
        probability: enough ? (history.won + .5) / (history.n + 1) : null,
      );
    }
    if (history.n == 0 || base == 1) {
      return Estimate(
        host: host,
        history: history,
        scope: scope,
        direct: direct,
        base: base,
        probability: base,
        kind: '추첨 기준',
      );
    }
    // Smooth the observed/expected win ratio and bound its influence.
    final reference = history.known > 0
        ? history.slots / history.applicants
        : base;
    final expected = history.n * reference;
    final factor = min(2.0, max(.5, (history.won + 3) / (expected + 3)));
    return Estimate(
      host: host,
      history: history,
      scope: scope,
      direct: direct,
      base: base,
      factor: factor,
      expected: expected,
      probability: base * factor / (1 - base + base * factor),
      kind: direct == null ? '주최사 기준' : '인원 기준',
    );
  };
}

String shift(String date, int days) => DateTime.parse(
  '${date}T00:00:00Z',
).add(Duration(days: days)).toIso8601String().substring(0, 10);

/// Recorded entries applied within the last [days] days (0 = all).
List<Json> records(List<Json> events, String today, int days) {
  final from = days == 0 ? '' : shift(today, 1 - days);
  return [
    for (final e in events)
      if (_recorded.contains(e['state']) &&
          (days == 0 ||
              _day(e).compareTo(from) >= 0 && _day(e).compareTo(today) <= 0))
        e,
  ];
}

class Summary {
  final int won, lost, pending, known;
  final double? atLeastOne;
  const Summary(this.won, this.lost, this.pending, this.known, this.atLeastOne);
  int get decided => won + lost;
  int get total => decided + pending;
  double? get rate => decided == 0 ? null : won / decided;

  factory Summary.of(Iterable<Json> rows) {
    var won = 0, lost = 0, pending = 0, known = 0;
    var logMiss = 0.0;
    for (final e in rows) {
      if (e['state'] == 'won') won++;
      if (e['state'] == 'lost') lost++;
      if (e['state'] == 'entered') {
        pending++;
        final p = chance(e);
        if (p != null) {
          known++;
          logMiss += log(1 - p);
        }
      }
    }
    final atLeastOne = known == 0
        ? null
        : logMiss == double.negativeInfinity
        ? 1.0
        : min(1 - 2.220446049250313e-16, 1 - exp(logMiss));
    return Summary(won, lost, pending, known, atLeastOne);
  }
}

/// Win rate per [key] (such as method), best first.
List<(String, Summary)> breakdown(List<Json> rows, String key) {
  final groups = <String, List<Json>>{};
  for (final e in rows) {
    if (!_recorded.contains(e['state'])) continue;
    final name = (e[key] ?? '').toString();
    groups.putIfAbsent(name.isEmpty ? '기타' : name, () => []).add(e);
  }
  final out = [
    for (final MapEntry(:key, :value) in groups.entries)
      (key, Summary.of(value)),
  ];
  final order = {for (final (i, r) in out.indexed) r.$1: i};
  out.sort((a, b) {
    final byRate = (b.$2.rate ?? -1).compareTo(a.$2.rate ?? -1);
    if (byRate != 0) return byRate;
    final byDecided = b.$2.decided.compareTo(a.$2.decided);
    return byDecided != 0 ? byDecided : order[a.$1]!.compareTo(order[b.$1]!);
  });
  return out;
}

class Bin {
  final String from, to, label;
  final Summary summary;
  const Bin(this.from, this.to, this.label, this.summary);
}

/// Six periods of win rate. A period without results stays a gap.
List<Bin> trend(List<Json> rows, String today, int days) {
  return List.generate(6, (i) {
    String from, to, label;
    if (days != 0) {
      final step = days ~/ 6;
      from = shift(today, 1 - days + i * step);
      to = shift(from, step - 1);
      label = from.substring(5).replaceFirst('-', '.');
    } else {
      final start = DateTime.utc(
        int.parse(today.substring(0, 4)),
        int.parse(today.substring(5, 7)) + i - 5,
      );
      from = start.toIso8601String().substring(0, 10);
      label = '${start.month}월';
      final next = DateTime.utc(start.year, start.month + 1);
      to = shift(next.toIso8601String().substring(0, 10), -1);
      if (to.compareTo(today) > 0) to = today;
    }
    return Bin(
      from,
      to,
      label,
      Summary.of(
        rows.where(
          (e) => _day(e).compareTo(from) >= 0 && _day(e).compareTo(to) <= 0,
        ),
      ),
    );
  });
}
