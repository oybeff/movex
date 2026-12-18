import '../../freight/data/freight_api.dart';
import 'delivery_api.dart';

/// Рейс грузовика: «Yuk tashish» или доставка материала. Для вкладок
/// «Buyurtmalar» и «Daromad» и цифр дня — до 18.12.2026 они считали только
/// спецтехнику, и водитель Labo видел там вечный ноль.
class TruckJob {
  TruckJob.freight(FreightOrder this.freight)
      : delivery = null,
        id = freight.id,
        title = freight.vehicleName,
        route = '${freight.fromAddress ?? '—'} → ${freight.toAddress ?? '—'}',
        earning = freight.driverFee - freight.commission,
        createdAt = freight.createdAt,
        doneAt = freight.finishedAt ?? freight.createdAt,
        active = freight.busyForDriver,
        done = freight.status == 'done';

  TruckJob.delivery(DeliveryOrder this.delivery)
      : freight = null,
        id = delivery.id,
        title = delivery.title,
        route = '${delivery.pickupAddress ?? '—'} → ${delivery.deliveryAddress ?? '—'}',
        earning = delivery.fee - delivery.commission,
        createdAt = delivery.createdAt,
        doneAt = delivery.updatedAt,
        active = delivery.active,
        done = delivery.status == 'delivered';

  final FreightOrder? freight;
  final DeliveryOrder? delivery;
  final int id;
  final String title;
  final String route;
  final double earning;
  final DateTime createdAt;
  final DateTime doneAt;
  final bool active;
  final bool done;

  static List<TruckJob> from(List<FreightOrder> f, List<DeliveryOrder> d) =>
      [...f.map(TruckJob.freight), ...d.map(TruckJob.delivery)]..sort((a, b) => b.createdAt.compareTo(a.createdAt));

  /// Не водитель грузовика или нет сети — пустой список.
  static Future<List<TruckJob>> load() async {
    var f = const <FreightOrder>[];
    var d = const <DeliveryOrder>[];
    await Future.wait([
      FreightApi().driverOrders().then((v) => f = v).catchError((_) => f),
      DeliveryApi().orders().then((v) => d = v).catchError((_) => d),
    ]);
    return from(f, d);
  }
}
