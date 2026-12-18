import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/constants/material_types.dart';
import '../../../core/models/material_model.dart';
import '../../../core/services/material_service.dart';
import '../../../core/widgets/material_type_icon.dart';
import '../../freight/data/freight_api.dart';
import '../../freight/presentation/freight_track_page.dart';
import '../../materials/presentation/pages/material_track_page.dart';
import '../presentation/widgets/taxi_ui.dart';

/// Заказ клиента, который не спецтехника: грузовик или материал. Нужен
/// «Buyurtmalarim», счётчику в профиле и плашке на главной — до 18.12.2026
/// там были только экскаваторы, и свой заказ на Labo клиент найти не мог.
class ClientJob {
  ClientJob.freight(FreightOrder o)
      : title = o.vehicleName,
        from = o.fromAddress,
        to = o.toAddress,
        total = o.price,
        createdAt = o.createdAt,
        active = o.active,
        cancelled = o.status == 'cancelled',
        status = 'freight.st_${o.status}'.tr(),
        photo = ((bg) => TruckPhoto(iconUrl: o.vehicleIcon, code: o.vehicleCode, width: 44, height: 44, background: bg)),
        page = (() => FreightTrackPage(order: o));

  ClientJob.material(MaterialOrderModel o)
      : title = o.productTitle ?? MaterialTypes.label(o.materialType),
        from = o.pickupAddress,
        to = o.deliveryAddress,
        total = o.goodsAmount + (o.driverFee ?? o.deliveryFee),
        createdAt = o.createdAt.toLocal(),
        active = !o.isClosed && !o.isDelivered,
        cancelled = o.isClosed,
        status = _materialStatus(o),
        photo = ((_) => MaterialTypeIcon(o.materialType, size: 38)),
        page = (() => MaterialTrackPage(order: o));

  final String title;
  final String? from;
  final String? to;
  final double total;
  final DateTime createdAt;
  final bool active;
  final bool cancelled;
  final String status;
  final Widget Function(Color background) photo;
  final Widget Function() page;

  Future<void> open(BuildContext context) =>
      Navigator.of(context).push<void>(MaterialPageRoute(builder: (_) => page()));

  static String _materialStatus(MaterialOrderModel o) {
    if (o.isDelivered) return 'material_orders.st_delivered'.tr();
    if (o.status == 'rejected') return 'material_orders.st_rejected'.tr();
    if (o.isClosed) return 'material_orders.st_cancelled'.tr();
    if (o.isPending) return 'material_orders.st_waiting_seller'.tr();
    return switch (o.deliveryStatus) {
      'accepted' => 'material_orders.st_accepted'.tr(),
      'picked_up' => 'material_orders.st_picked_up'.tr(),
      'arrived' => 'material_orders.st_arrived'.tr(),
      _ => 'freight.st_searching'.tr(),
    };
  }

  /// Новые сверху. Ошибка одного вида не прячет другой.
  static Future<List<ClientJob>> load() async {
    final out = <ClientJob>[];
    await Future.wait([
      FreightApi().myOrders().then((l) => out.addAll(l.map(ClientJob.freight))).catchError((_) {}),
      MaterialService().getOrders().then((l) => out.addAll(l.map(ClientJob.material))).catchError((_) {}),
    ]);
    return out..sort((a, b) => b.createdAt.compareTo(a.createdAt));
  }
}
