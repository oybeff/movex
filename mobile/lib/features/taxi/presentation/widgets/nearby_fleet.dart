import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/widgets.dart';
import 'package:yandex_mapkit/yandex_mapkit.dart';

import '../../../../core/constants/equipment_types.dart';
import '../../data/taxi_service.dart';
import 'taxi_map_layer.dart';

/// Техника вокруг клиента на карте — главная и шаг «поиск» (ТЗ
/// Шерзодбека 11–12.12.2026: синие машины из Figma без круга, «huddi
/// yurayotganga o'xshab harakatlanish kerak»).
///
/// Источник решает сервер (`GET /equipment/nearby`):
/// * live=true — живые водители рядом (их не меньше порога из админки).
///   Точка приходит раз в 10 с, между ними машина плавно доезжает.
/// * live=false, demo=true — живых мало: несколько демо-машин катаются по
///   дорогам вокруг точки (решение владельца 13.12.2026). Как только живых
///   станет достаточно, сервер переключит сам, без новой версии.
/// * оба false — пусто.
class NearbyFleet extends ChangeNotifier {
  NearbyFleet(this._api);

  final TaxiService _api;

  /// Можно ли сейчас рисовать: главная видна (её не закрыл другой экран)
  /// и приложение на экране. Иначе кадры не считаются вовсе — раньше
  /// машины перерисовывали карту 10 раз в секунду и ПОД другими
  /// экранами, и всё приложение тормозило (Шерзодбек 15.12.2026).
  bool Function()? canPaint;

  static const _frame = Duration(milliseconds: 200);
  static const _refetch = Duration(seconds: 10);
  static const _demoCount = 7;
  static const _demoSpeed = 7.0; // м/с ≈ 25 км/ч

  List<MapObject> _objects = const [];
  List<MapObject> get objects => _objects;

  Point? _center;
  String? _type;
  bool _live = false;
  bool _active = false;
  int _gen = 0;

  final Map<String, _Car> _cars = {};
  final Map<String, TaxiMarker> _icons = {};
  Timer? _tick;
  Timer? _fetch;

  /// Показать технику вокруг [center]; [type] null — все типы (главная).
  /// Повторный вызов с той же точкой (±600 м) и типом ничего не сбрасывает.
  void show(Point center, {String? type}) {
    final same = _active && _type == type && _center != null && _dist(_center!, center) < 600;
    _center = center;
    if (same) return;
    _type = type;
    _active = true;
    final gen = ++_gen;
    _cars.clear();
    _live = false;
    _load(gen);
    _fetch?.cancel();
    _fetch = Timer.periodic(_refetch, (_) => _load(gen));
    _tick ??= Timer.periodic(_frame, (_) => _step());
  }

  void hide() {
    _active = false;
    _gen++;
    _fetch?.cancel();
    _fetch = null;
    _tick?.cancel();
    _tick = null;
    _cars.clear();
    if (_objects.isNotEmpty) {
      _objects = const [];
      notifyListeners();
    }
  }

  @override
  void dispose() {
    hide();
    super.dispose();
  }

  Future<void> _load(int gen) async {
    final c = _center;
    if (c == null) return;
    NearbyFleetData data;
    try {
      data = await _api.nearby(c.latitude, c.longitude, type: _type);
    } catch (_) {
      // Сервер не ответил — пусто. Демо без сервера больше не включается:
      // с 16.12.2026 оно по умолчанию выключено (Шерзодбек: «qotyapti»).
      data = const NearbyFleetData(live: false, demo: false, items: []);
    }
    if (gen != _gen || !_active) return;
    if (data.live) {
      if (!_live) _cars.clear();
      _live = true;
      await _applyLive(data.items);
    } else {
      if (_live) _cars.clear();
      _live = false;
      if (!data.demo) {
        _cars.clear();
      } else if (_cars.isEmpty) {
        await _spawnDemo(gen, c);
      }
    }
  }

  Future<void> _applyLive(List<NearbyCar> items) async {
    final now = DateTime.now();
    final seen = <String>{};
    for (final it in items) {
      seen.add(it.id);
      await _icon(it.type);
      final to = Point(latitude: it.lat, longitude: it.lon);
      final car = _cars[it.id];
      if (car == null) {
        _cars[it.id] = _Car.live(it.type, to);
      } else {
        // Доезжает от текущего места до новой точки к следующему опросу
        car.liveFrom = car.position(now);
        car.liveTo = to;
        car.liveStart = now;
      }
    }
    _cars.removeWhere((id, _) => !seen.contains(id));
  }

  Future<void> _spawnDemo(int gen, Point c) async {
    final rnd = math.Random(c.latitude.toStringAsFixed(3).hashCode ^ c.longitude.toStringAsFixed(3).hashCode);
    final pool = _type != null && EquipmentTypes.markerPhoto(_type) != null
        ? [_type!]
        : EquipmentTypes.markerPhotoCodes;
    final routes = <Future<void>>[];
    for (var i = 0; i < _demoCount; i++) {
      final type = pool[rnd.nextInt(pool.length)];
      final a = _offset(c, 250 + rnd.nextDouble() * 1100, rnd.nextDouble() * 2 * math.pi);
      final b = _offset(a, 500 + rnd.nextDouble() * 900, rnd.nextDouble() * 2 * math.pi);
      final id = 'demo$i';
      routes.add(() async {
        await _icon(type);
        final path = await TaxiRoute.between(a, b);
        if (gen != _gen || _live) return;
        _cars[id] = _Car.demo(type, path, rnd.nextDouble(), DateTime.now());
      }());
    }
    await Future.wait(routes);
  }

  Future<void> _icon(String? type) async {
    for (final m in [false, true]) {
      final k = '$type|$m';
      if (_icons.containsKey(k)) continue;
      try {
        _icons[k] = await TaxiMarkers.vehicle(type, mirrored: m);
      } catch (_) {}
    }
  }

  void _step() {
    if (!_active) return;
    if (_cars.isEmpty && _objects.isEmpty) return;
    if (canPaint != null && !canPaint!()) return;
    if (WidgetsBinding.instance.lifecycleState != AppLifecycleState.resumed) return;
    final now = DateTime.now();
    final out = <MapObject>[];
    _cars.forEach((id, car) {
      final p = car.position(now);
      final icon = _icons['${car.type}|${car.headingWest(now)}'];
      if (icon == null) return;
      out.add(icon.at('fleet_$id', p, z: .5));
    });
    if (out.isEmpty && _objects.isEmpty) return;
    _objects = out;
    notifyListeners();
  }

  static double _dist(Point a, Point b) {
    final dy = (a.latitude - b.latitude) * 111000;
    final dx = (a.longitude - b.longitude) * 111000 * math.cos(a.latitude * math.pi / 180);
    return math.sqrt(dx * dx + dy * dy);
  }

  static Point _offset(Point p, double meters, double angle) => Point(
        latitude: p.latitude + meters * math.cos(angle) / 111000,
        longitude: p.longitude + meters * math.sin(angle) / (111000 * math.cos(p.latitude * math.pi / 180)),
      );
}

class _Car {
  _Car.live(this.type, Point at)
      : liveFrom = at,
        liveTo = at,
        liveStart = DateTime.now(),
        path = const [],
        _lens = const [],
        _total = 0,
        _start = DateTime.now(),
        _offset = 0;

  _Car.demo(this.type, List<Point> pts, double phase, DateTime now)
      : path = pts,
        _lens = _cumulative(pts),
        _total = _cumulative(pts).last,
        _start = now,
        _offset = phase;

  final String? type;

  // Живая: от liveFrom к liveTo за время между опросами
  Point? liveFrom;
  Point? liveTo;
  DateTime? liveStart;

  // Демо: туда-обратно по маршруту
  final List<Point> path;
  final List<double> _lens;
  final double _total;
  final DateTime _start;
  final double _offset;

  bool _west = false;
  Point? _last;

  Point position(DateTime now) {
    final Point p;
    if (path.length < 2 || _total <= 0) {
      final a = liveFrom!, b = liveTo!;
      final t = (now.difference(liveStart!).inMilliseconds / NearbyFleet._refetch.inMilliseconds).clamp(0.0, 1.0);
      p = Point(
        latitude: a.latitude + (b.latitude - a.latitude) * t,
        longitude: a.longitude + (b.longitude - a.longitude) * t,
      );
    } else {
      final travelled = _offset * _total * 2 + now.difference(_start).inMilliseconds / 1000 * NearbyFleet._demoSpeed;
      var d = travelled % (_total * 2);
      if (d > _total) d = _total * 2 - d; // обратно
      p = _at(d);
    }
    final last = _last;
    if (last != null && (p.longitude - last.longitude).abs() > 1e-7) {
      _west = p.longitude < last.longitude;
    }
    _last = p;
    return p;
  }

  bool headingWest(DateTime now) => _west;

  Point _at(double d) {
    var i = 1;
    while (i < _lens.length - 1 && _lens[i] < d) {
      i++;
    }
    final seg = _lens[i] - _lens[i - 1];
    final t = seg <= 0 ? 0.0 : (d - _lens[i - 1]) / seg;
    final a = path[i - 1], b = path[i];
    return Point(
      latitude: a.latitude + (b.latitude - a.latitude) * t,
      longitude: a.longitude + (b.longitude - a.longitude) * t,
    );
  }

  static List<double> _cumulative(List<Point> pts) {
    final out = <double>[0];
    for (var i = 1; i < pts.length; i++) {
      out.add(out.last + NearbyFleet._dist(pts[i - 1], pts[i]));
    }
    return out;
  }
}
