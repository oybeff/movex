import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:yandex_mapkit/yandex_mapkit.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../support/presentation/support_pages.dart';
import '../../taxi/data/taxi_geo.dart';
import '../../taxi/presentation/widgets/order_map.dart';
import '../../taxi/presentation/widgets/taxi_ui.dart';
import '../data/freight_api.dart';
import 'freight_flow.dart';

/// Заказ «Yuk tashish» на карте: поиск водителя → едет → груз в пути →
/// готово. Вид и порядок — как у экскаватора (Шерзодбек 18.12.2026:
/// «shu tarzda qidirishi kerak»).
class FreightTrackPage extends StatefulWidget {
  const FreightTrackPage({super.key, required this.order});

  final FreightOrder order;

  @override
  State<FreightTrackPage> createState() => _FreightTrackPageState();
}

class _FreightTrackPageState extends State<FreightTrackPage> with OrderPolling<FreightTrackPage> {
  final _api = FreightApi();
  late FreightOrder _o = widget.order;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    startPolling();
  }

  @override
  Future<void> refreshOrder() async {
    try {
      final o = (await _api.myOrders()).where((x) => x.id == _o.id).firstOrNull;
      if (o == null || !mounted) return;
      setState(() => _o = o);
      if (!o.active) stopPolling();
    } catch (_) {}
  }

  Future<void> _act(Future<FreightOrder> Function(int) action, String question) async {
    if (!await confirmOrderAction(context, question) || !mounted) return;
    setState(() => _busy = true);
    try {
      await action(_o.id);
      await refreshOrder();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(getErrorMessage(e))));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final o = _o;
    final searching = o.status == 'searching';
    final waited = DateTime.now().difference(o.createdAt).inMinutes >= 2;
    final carrying = o.status == 'loaded' || o.status == 'arrived';
    return OrderTrackBody(OrderTrackView(
      a: TaxiPlace(o.fromLat, o.fromLon, o.fromAddress),
      b: TaxiPlace(o.toLat, o.toLon, o.toAddress),
      searching: searching,
      vehicle: o.driverLat == null || o.driverLon == null
          ? null
          : Point(latitude: o.driverLat!, longitude: o.driverLon!),
      vehicleCode: o.vehicleCode,
      title: 'freight.st_${o.status}'.tr(),
      hint: switch (o.status) {
        'searching' => waited ? 'order_map.search_long'.tr() : 'order_map.search_hint'.tr(),
        'accepted' => 'order_map.coming_hint'.tr(),
        'loaded' => 'order_map.loaded_hint'.tr(),
        'arrived' => 'order_map.arrived_hint'.tr(),
        'done' => 'order_map.done_hint'.tr(),
        _ => 'order_map.cancelled_hint'.tr(),
      },
      photo: TruckPhoto(iconUrl: o.vehicleIcon, code: o.vehicleCode, width: 64, height: 44, background: AppPalette.page),
      name: [o.vehicleName, if (o.bodyType != null) bodyName(o.bodyType)].join(' · '),
      price: '${freightSum(o.price)} · ${o.cash ? 'taxi.pay_cash'.tr() : 'taxi.pay_balance'.tr()}',
      rows: [
        ('freight.from'.tr(), o.fromAddress ?? '—'),
        ('freight.to'.tr(), o.toAddress ?? '—'),
        ('freight.distance'.tr(), '${o.distanceKm.toStringAsFixed(1)} km'),
        ('taxi.when'.tr(), o.scheduledAt == null ? 'taxi.now'.tr() : taxiDate(o.scheduledAt!, withTime: true)),
        if (o.needsLoader) ('order_map.loader'.tr(), 'common.yes'.tr()),
      ],
      driverName: o.driverName,
      driverPlate: o.driverPlate,
      driverPhone: o.active ? o.driverPhone : null,
      actions: [
        if (carrying) ...[
          if (o.cash)
            Text('freight.pay_driver_cash'.tr(args: [freightSum(o.price)]), style: AppTypography.bodyMMedium),
          ElevatedButton(
            onPressed: _busy ? null : () => _act(_api.finish, 'freight.finish_q'.tr()),
            child: Text('freight.finish'.tr()),
          ),
        ],
        if (searching || o.status == 'accepted')
          OutlinedButton(
            onPressed: _busy ? null : () => _act(_api.cancel, 'freight.cancel_q'.tr()),
            child: Text('taxi.cancel_order'.tr()),
          ),
        if (!o.active)
          ElevatedButton(onPressed: () => Navigator.of(context).maybePop(), child: Text('taxi.done'.tr())),
        if (!searching && o.status != 'cancelled')
          TextButton(
            onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => OpenDisputePage(kind: 'freight', orderId: o.id))),
            child: Text('dispute.report'.tr()),
          ),
      ],
    ));
  }
}
