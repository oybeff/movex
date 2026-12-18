import 'dart:async';
import 'dart:math' as math;

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:yandex_mapkit/yandex_mapkit.dart';

import '../../../../core/theme/app_tokens.dart';
import '../../../../core/widgets/h_icon.dart';
import '../../../../core/widgets/map_or_placeholder.dart';
import '../../data/taxi_geo.dart';
import 'taxi_map_layer.dart';
import 'taxi_ui.dart';

/// Карта на весь экран и белая шторка снизу — тот же вид, что у заказа
/// экскаватора. На нём стоят «Yuk tashish» и стройматериалы: Шерзодбек
/// 18.12.2026 — «hamma mashinaga buyurtma berishni shunday qiling, shu
/// tarzda bo'lsin».
class OrderMapScaffold extends StatefulWidget {
  const OrderMapScaffold({
    super.key,
    required this.a,
    this.b,
    this.pulse = false,
    this.vehicle,
    this.vehicleCode,
    required this.child,
  });

  /// Откуда (или единственная точка).
  final TaxiPlace a;
  final TaxiPlace? b;

  /// Круги поиска вокруг точки А.
  final bool pulse;

  /// Живая точка машины и её фото.
  final Point? vehicle;
  final String? vehicleCode;

  /// Содержимое шторки.
  final Widget child;

  @override
  State<OrderMapScaffold> createState() => _OrderMapScaffoldState();
}

class _OrderMapScaffoldState extends State<OrderMapScaffold> {
  YandexMapController? _map;
  final _sheetKey = GlobalKey();
  List<MapObject> _objects = const [];
  Offset? _pulseAt;
  int _seq = 0;
  String? _fitted;

  @override
  void initState() {
    super.initState();
    _draw();
  }

  @override
  void didUpdateWidget(OrderMapScaffold old) {
    super.didUpdateWidget(old);
    if (old.a.lat != widget.a.lat ||
        old.a.lon != widget.a.lon ||
        old.a.address != widget.a.address ||
        old.b?.lat != widget.b?.lat ||
        old.b?.lon != widget.b?.lon ||
        old.vehicle?.latitude != widget.vehicle?.latitude ||
        old.vehicle?.longitude != widget.vehicle?.longitude ||
        old.pulse != widget.pulse) {
      _draw();
    }
  }

  static String? _short(TaxiPlace p) => p.label.isEmpty ? null : p.label;

  Future<void> _draw() async {
    if (MapOrPlaceholder.isWeb) return;
    final seq = ++_seq;
    final a = widget.a, b = widget.b, v = widget.vehicle;
    final out = <MapObject>[
      (await TaxiMarkers.pointA(_short(a))).at('a', a.point),
      if (b != null) (await TaxiMarkers.pointB(_short(b))).at('b', b.point),
      if (v != null) (await TaxiMarkers.vehicle(widget.vehicleCode ?? 'freight_truck', width: 72)).at('v', v, z: 3),
    ];
    if (!mounted || seq != _seq) return;
    setState(() => _objects = out);
    // Камеру двигаем, когда поменялись точки заказа, а не при каждом шаге машины
    final key = '${a.lat},${a.lon}|${b?.lat},${b?.lon}|${v != null}';
    if (_fitted != key) {
      _fitted = key;
      WidgetsBinding.instance.addPostFrameCallback((_) => _fit());
    }
    if (b != null) {
      final line = await TaxiRoute.between(a.point, b.point);
      if (!mounted || seq != _seq) return;
      setState(() => _objects = [
            PolylineMapObject(
              mapId: const MapObjectId('route'),
              polyline: Polyline(points: line),
              strokeColor: AppPalette.brand,
              strokeWidth: 4,
            ),
            ...out,
          ]);
    }
  }

  double _sheetH = 0;

  /// Шторка выросла или сжалась (сменился этап) — точки снова над ней.
  void _refitIfSheetChanged() {
    final h = _sheetKey.currentContext?.size?.height ?? 0;
    if (!mounted || (h - _sheetH).abs() < 24) return;
    _sheetH = h;
    _fit();
  }

  Future<void> _fit() async {
    final map = _map;
    if (map == null || !mounted) return;
    final mq = MediaQuery.of(context);
    final dpr = mq.devicePixelRatio;
    final sheet = _sheetKey.currentContext?.size?.height ?? mq.size.height * .5;
    final top = mq.padding.top + 72;
    final bottom = math.max(mq.size.height - sheet - 24, top + 120);
    final pts = [widget.a.point, if (widget.b != null) widget.b!.point, if (widget.vehicle != null) widget.vehicle!];
    final p = pts.first;
    final box = pts.length == 1
        ? BoundingBox(
            northEast: Point(latitude: p.latitude + .004, longitude: p.longitude + .005),
            southWest: Point(latitude: p.latitude - .004, longitude: p.longitude - .005),
          )
        : TaxiRoute.bounds(pts);
    try {
      await map.moveCamera(
        CameraUpdate.newGeometry(
          Geometry.fromBoundingBox(box),
          focusRect: ScreenRect(
            topLeft: ScreenPoint(x: 32 * dpr, y: top * dpr),
            bottomRight: ScreenPoint(x: (mq.size.width - 32) * dpr, y: bottom * dpr),
          ),
        ),
        animation: const MapAnimation(duration: .5),
      );
    } catch (_) {}
  }

  Future<void> _updatePulse() async {
    final p = await _map?.getScreenPoint(widget.a.point);
    if (!mounted || p == null) return;
    final dpr = MediaQuery.of(context).devicePixelRatio;
    setState(() => _pulseAt = Offset(p.x / dpr, p.y / dpr));
  }

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    WidgetsBinding.instance.addPostFrameCallback((_) => _refitIfSheetChanged());
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: Stack(children: [
        Positioned.fill(
          child: MapOrPlaceholder(
            hintKey: 'taxi.map_web_hint',
            mapBuilder: (_) => YandexMap(
              mapObjects: _objects,
              onMapCreated: (c) {
                _map = c;
                _fit();
              },
              onCameraPositionChanged: (_, __, finished) {
                if (finished && widget.pulse) _updatePulse();
              },
            ),
          ),
        ),
        if (widget.pulse && _pulseAt != null)
          Positioned(left: _pulseAt!.dx - 120, top: _pulseAt!.dy - 120, child: const SearchPulse(size: 240)),
        Positioned(
          top: mq.padding.top + AppSpacing.sm,
          left: AppSpacing.gutter,
          child: MapIconButton(icon: 'back', label: 'auth.back'.tr(), onTap: () => Navigator.of(context).maybePop()),
        ),
        Align(
          alignment: Alignment.bottomCenter,
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: mq.size.height * .78),
            child: TaxiSheet(
              key: _sheetKey,
              bottomInset: mq.padding.bottom,
              child: Flexible(child: SingleChildScrollView(child: widget.child)),
            ),
          ),
        ),
      ]),
    );
  }
}

/// Состояние заказа на карте: одно и то же для грузов и материалов.
class OrderTrackView {
  const OrderTrackView({
    required this.a,
    this.b,
    required this.title,
    this.hint,
    this.searching = false,
    this.vehicle,
    this.vehicleCode,
    this.photo,
    required this.name,
    required this.price,
    this.rows = const [],
    this.driverName,
    this.driverPlate,
    this.driverPhone,
    this.actions = const [],
  });

  final TaxiPlace a;
  final TaxiPlace? b;
  final String title;
  final String? hint;

  /// Полоска загрузки и круги на карте.
  final bool searching;
  final Point? vehicle;
  final String? vehicleCode;
  final Widget? photo;
  final String name;
  final String price;
  final List<(String, String)> rows;
  final String? driverName;
  final String? driverPlate;
  final String? driverPhone;
  final List<Widget> actions;
}

class OrderTrackBody extends StatelessWidget {
  const OrderTrackBody(this.v, {super.key});

  final OrderTrackView v;

  @override
  Widget build(BuildContext context) {
    const pad = EdgeInsets.symmetric(horizontal: AppSpacing.gutter);
    return OrderMapScaffold(
      a: v.a,
      b: v.b,
      pulse: v.searching,
      vehicle: v.vehicle,
      vehicleCode: v.vehicleCode,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (v.searching) ...[
          const Padding(
            padding: pad,
            child: ClipRRect(
              borderRadius: BorderRadius.all(Radius.circular(2)),
              child: LinearProgressIndicator(
                  minHeight: 4, color: AppPalette.brand, backgroundColor: AppPalette.brandSubtle),
            ),
          ),
          const SizedBox(height: AppSpacing.lg),
        ],
        SheetTitle(v.title),
        if (v.hint != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 6, AppSpacing.gutter, 0),
            child: Text(v.hint!, style: AppTypography.subtitle),
          ),
        const SizedBox(height: 14),
        if (v.driverName != null)
          Container(
            margin: const EdgeInsets.fromLTRB(AppSpacing.gutter, 0, AppSpacing.gutter, 10),
            padding: const EdgeInsets.all(AppSpacing.md),
            decoration: BoxDecoration(color: AppPalette.brandSubtle, borderRadius: BorderRadius.circular(AppRadius.lg)),
            child: Row(children: [
              ProfileAvatar(
                size: 44,
                initials: v.driverName!
                    .trim()
                    .split(RegExp(r'\s+'))
                    .where((p) => p.isNotEmpty)
                    .take(2)
                    .map((p) => p.characters.first.toUpperCase())
                    .join(),
              ),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(v.driverName!, style: AppTypography.bodyMedium),
                  if (v.driverPlate != null) Text(v.driverPlate!, style: AppTypography.captionS),
                ]),
              ),
              if (v.driverPhone != null)
                Material(
                  color: AppPalette.surface,
                  shape: const CircleBorder(),
                  child: IconButton(
                    tooltip: 'freight.call_driver'.tr(),
                    icon: const HIcon(Icons.call_outlined, color: AppPalette.brand),
                    onPressed: () => launchUrl(
                        Uri.parse('tel:+${v.driverPhone!.replaceAll(RegExp(r'[^0-9]'), '')}')),
                  ),
                ),
            ]),
          ),
        Container(
          margin: pad,
          padding: const EdgeInsets.all(AppSpacing.md),
          decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(AppRadius.lg)),
          child: Column(children: [
            Row(children: [
              if (v.photo != null) ...[
                SizedBox(width: 64, height: 44, child: Center(child: v.photo)),
                const SizedBox(width: AppSpacing.md),
              ],
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(v.name, style: AppTypography.bodyMMedium),
                  Text(v.price, style: AppTypography.captionS),
                ]),
              ),
            ]),
            const SizedBox(height: AppSpacing.sm),
            for (final (k, val) in v.rows) InfoRow(k, val),
          ]),
        ),
        for (final w in v.actions) Padding(padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 12, AppSpacing.gutter, 0), child: w),
      ]),
    );
  }
}

/// Опрос заказа раз в 5 секунд, пока экран открыт.
mixin OrderPolling<T extends StatefulWidget> on State<T> {
  Timer? _poll;

  Future<void> refreshOrder();

  void startPolling() {
    refreshOrder();
    _poll = Timer.periodic(const Duration(seconds: 5), (_) => refreshOrder());
  }

  void stopPolling() => _poll?.cancel();

  @override
  void dispose() {
    _poll?.cancel();
    super.dispose();
  }
}

/// Вопрос перед отменой или завершением. true — да.
Future<bool> confirmOrderAction(BuildContext context, String question) async =>
    await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        content: Text(question),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: Text('common.back'.tr())),
          TextButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text('common.confirm'.tr())),
        ],
      ),
    ) ??
    false;
