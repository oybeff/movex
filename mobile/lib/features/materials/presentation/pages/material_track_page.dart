import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:yandex_mapkit/yandex_mapkit.dart';

import '../../../../core/constants/material_types.dart';
import '../../../../core/models/material_model.dart';
import '../../../../core/services/material_service.dart';
import '../../../../core/theme/app_tokens.dart';
import '../../../../core/utils/error_handler.dart';
import '../../../../core/widgets/material_type_icon.dart';
import '../../../freight/presentation/freight_flow.dart' show freightSum;
import '../../../support/presentation/support_pages.dart';
import '../../../taxi/data/taxi_geo.dart';
import '../../../taxi/presentation/widgets/order_map.dart';

/// Material buyurtmasi xaritada: sotuvchi → haydovchi qidirish → yo'lda →
/// yetkazildi. «Yuk tashish» va ekskavator bilan bir xil ko'rinish.
class MaterialTrackPage extends StatefulWidget {
  const MaterialTrackPage({super.key, required this.order});

  final MaterialOrderModel order;

  @override
  State<MaterialTrackPage> createState() => _MaterialTrackPageState();
}

class _MaterialTrackPageState extends State<MaterialTrackPage> with OrderPolling<MaterialTrackPage> {
  final _service = MaterialService();
  late MaterialOrderModel _o = widget.order;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    startPolling();
  }

  bool get _over => _o.isClosed || _o.isDelivered;

  @override
  Future<void> refreshOrder() async {
    try {
      final o = (await _service.getOrders()).where((x) => x.id == _o.id).firstOrNull;
      if (o == null || !mounted) return;
      setState(() => _o = o);
      if (_over) stopPolling();
    } catch (_) {}
  }

  Future<void> _act(Future<MaterialOrderModel> Function(int) action, String question) async {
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

  /// (заголовок, пояснение) на каждый этап.
  (String, String) get _stage {
    final o = _o;
    if (o.isDelivered) return ('material_orders.st_delivered'.tr(), 'order_map.done_hint'.tr());
    if (o.status == 'rejected') return ('material_orders.st_rejected'.tr(), 'order_map.cancelled_hint'.tr());
    if (o.isClosed) return ('material_orders.st_cancelled'.tr(), 'order_map.cancelled_hint'.tr());
    if (o.isPending) return ('material_orders.st_waiting_seller'.tr(), 'order_map.seller_hint'.tr());
    return switch (o.deliveryStatus) {
      'accepted' => ('material_orders.st_accepted'.tr(), 'order_map.pickup_hint'.tr()),
      'picked_up' => ('material_orders.st_picked_up'.tr(), 'order_map.loaded_hint'.tr()),
      'arrived' => ('material_orders.st_arrived'.tr(), 'order_map.arrived_hint'.tr()),
      _ => ('freight.st_searching'.tr(), 'order_map.search_hint'.tr()),
    };
  }

  @override
  Widget build(BuildContext context) {
    final o = _o;
    final (title, hint) = _stage;
    final from = o.pickupLat == null || o.pickupLon == null
        ? null
        : TaxiPlace(o.pickupLat!, o.pickupLon!, o.pickupAddress);
    final to = o.deliveryLat == null || o.deliveryLon == null
        ? null
        : TaxiPlace(o.deliveryLat!, o.deliveryLon!, o.deliveryAddress);
    final q = o.quantity == o.quantity.roundToDouble() ? o.quantity.toStringAsFixed(0) : '${o.quantity}';
    final fee = o.driverFee ?? o.deliveryFee;
    return OrderTrackBody(OrderTrackView(
      a: from ?? to ?? TaxiGeo.tashkent,
      b: from == null ? null : to,
      searching: !_over && !o.onTheWay && o.deliveryStatus != 'accepted',
      vehicle: o.driverLat == null || o.driverLon == null
          ? null
          : Point(latitude: o.driverLat!, longitude: o.driverLon!),
      vehicleCode: o.vehicleCode,
      title: title,
      hint: hint,
      photo: MaterialTypeIcon(o.materialType, size: 40),
      name: '${o.productTitle ?? MaterialTypes.label(o.materialType)} · $q ${o.unitLabel}',
      price: freightSum(o.goodsAmount + fee),
      rows: [
        ('materials.goods'.tr(), freightSum(o.goodsAmount)),
        ('${'materials.delivery'.tr()} · ${o.vehicleName ?? o.vehicleCode}',
            '${freightSum(fee)} · ${o.cashDelivery ? 'taxi.pay_cash'.tr() : 'taxi.pay_balance'.tr()}'),
        ('materials.delivery_address'.tr(), o.deliveryAddress ?? '—'),
      ],
      driverName: o.driverName,
      driverPlate: o.driverPlate,
      driverPhone: _over ? null : o.driverPhone,
      actions: [
        if (o.onTheWay && !_over) ...[
          if (o.cashDelivery)
            Text('material_orders.pay_driver_cash'.tr(args: [freightSum(fee)]), style: AppTypography.bodyMMedium),
          ElevatedButton(
            onPressed: _busy ? null : () => _act(_service.confirmDelivery, 'material_orders.delivered_q'.tr()),
            child: Text('material_orders.delivered'.tr()),
          ),
        ] else if (o.cancellable)
          OutlinedButton(
            onPressed: _busy ? null : () => _act(_service.cancelOrder, 'material_orders.cancel_q'.tr()),
            child: Text('taxi.cancel_order'.tr()),
          ),
        if (_over)
          ElevatedButton(onPressed: () => Navigator.of(context).maybePop(), child: Text('taxi.done'.tr())),
        if (o.isConfirmed || o.isDelivered)
          TextButton(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => OpenDisputePage(kind: 'material', orderId: o.id, role: 'client'))),
            child: Text('dispute.report'.tr()),
          ),
      ],
    ));
  }
}
