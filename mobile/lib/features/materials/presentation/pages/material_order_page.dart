import 'dart:async';

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../../core/models/material_model.dart';
import '../../../../core/constants/material_types.dart';
import '../../../../core/services/material_service.dart';
import '../../../../core/theme/app_tokens.dart';
import '../../../../core/utils/error_handler.dart';
import '../../../../core/widgets/h_icon.dart';
import '../../../../core/widgets/material_type_icon.dart';
import '../../../freight/presentation/freight_flow.dart' show freightSum;
import '../../../taxi/data/taxi_geo.dart';
import '../../../taxi/presentation/pages/address_pick_page.dart';
import '../../../taxi/presentation/widgets/order_map.dart';
import '../../../taxi/presentation/widgets/taxi_sheets.dart';
import '../../../taxi/presentation/widgets/taxi_ui.dart';
import 'material_track_page.dart';

/// Material buyurtmasi — ekskavator buyurtmasi bilan bir xil ekran: xarita
/// (ombor → manzil) va pastda oyna (Sherzodbek 18.12.2026: «ularni ham
/// buyurtma kelishi bir xil bo'lsin hammasi»).
///
/// HISOBNI SERVER QILADI. Miqdor o'zgarganda /materials/quote so'raladi
/// va ekranda aynan o'sha raqamlar chiqadi. Mashinani ham server tanlaydi
/// (og'irlikka qarab, narxi qo'yilganlardan eng kichigi).
class MaterialOrderPage extends StatefulWidget {
  const MaterialOrderPage({super.key, required this.product});

  final MaterialProductModel product;

  @override
  State<MaterialOrderPage> createState() => _MaterialOrderPageState();
}

class _MaterialOrderPageState extends State<MaterialOrderPage> {
  final _service = MaterialService();
  late final _qty = TextEditingController(text: _fmt(widget.product.minQuantity));
  final _comment = TextEditingController();

  MaterialQuoteModel? _quote;
  Timer? _debounce;
  bool _calculating = false;
  bool _sending = false;
  String? _error;

  /// Куда везти — где сейчас клиент; не нашли — просим выбрать.
  TaxiPlace? _dest;
  bool _locating = true;
  bool _cash = true;
  String _unit = 'unit'; // unit | tonne

  MaterialProductModel get p => widget.product;

  /// m³ tovarni tonnada ham buyurtma qilsa bo'ladi (Sherzodbek 24.11.2026).
  bool get _canTonnes => p.unit == 'm3' && p.unitWeightKg > 0;

  static String _fmt(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(2);

  double get _quantity => double.tryParse(_qty.text.replaceAll(' ', '').replaceAll(',', '.')) ?? 0;

  @override
  void initState() {
    super.initState();
    _qty.addListener(() {
      _debounce?.cancel();
      _debounce = Timer(const Duration(milliseconds: 400), _recalculate);
    });
    _recalculate();
    _locate();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _qty.dispose();
    _comment.dispose();
    super.dispose();
  }

  Future<void> _locate() async {
    final here = await TaxiGeo.current();
    if (!mounted || _dest != null) return;
    // Центр Ташкента вместо настоящей точки за адрес не выдаём
    if (TaxiGeo.denied || TaxiGeo.isFallback(here)) {
      setState(() => _locating = false);
      return;
    }
    setState(() {
      _dest = here;
      _locating = false;
    });
    _recalculate();
    final address = await TaxiGeo.addressAt(here);
    if (!mounted || address == null || !identical(_dest, here)) return;
    setState(() => _dest = here.withAddress(address));
  }

  Future<void> _pickDest() async {
    final place = await Navigator.of(context).push<TaxiPlace>(
      MaterialPageRoute(builder: (_) => AddressPickPage(from: _dest ?? TaxiGeo.tashkent, forSaving: true)),
    );
    if (place == null || !mounted) return;
    setState(() {
      _dest = place;
      _locating = false;
    });
    _recalculate();
  }

  /// Ответы приходят не по порядку: старый расчёт новый не затирает.
  int _seq = 0;

  Future<void> _recalculate() async {
    final seq = ++_seq;
    if (_quantity <= 0) {
      setState(() {
        _quote = null;
        _error = null;
      });
      return;
    }
    setState(() => _calculating = true);
    try {
      final q = await _service.quote(
        productId: p.id,
        quantity: _quantity,
        inputUnit: _unit,
        latitude: _dest?.lat,
        longitude: _dest?.lon,
      );
      if (!mounted || seq != _seq) return;
      setState(() {
        _quote = q;
        _error = null;
        _calculating = false;
      });
    } catch (e) {
      if (!mounted || seq != _seq) return;
      // Причина с сервера нужна человеку дословно: «eng kam buyurtma…»
      setState(() {
        _quote = null;
        _error = getErrorMessage(e);
        _calculating = false;
      });
    }
  }

  void _step(int dir) {
    final step = p.minQuantity >= 1 ? p.minQuantity : 1.0;
    final next = _quantity + dir * step;
    if (next < step) return;
    _qty.text = _fmt(next);
  }

  void _switchUnit() {
    final w = p.unitWeightKg;
    final next = _unit == 'unit' ? _quantity * w / 1000 : _quantity * 1000 / w;
    setState(() => _unit = _unit == 'unit' ? 'tonne' : 'unit');
    _qty.text = _fmt(next);
  }

  Future<void> _pickPayment() async {
    final r = await showChoiceSheet(
      context,
      title: 'material_orders.delivery_pay_title'.tr(),
      subtitle: 'order_map.goods_wallet_hint'.tr(),
      selected: _cash ? 'cash' : 'balance',
      items: [
        ChoiceItem('cash', 'material_orders.pay_cash'.tr(),
            subtitle: 'material_orders.pay_cash_hint'.tr(), icon: const TaxiIcon('cash', size: 22)),
        ChoiceItem('balance', 'material_orders.pay_wallet'.tr(),
            subtitle: 'material_orders.pay_wallet_hint'.tr(),
            icon: const HIcon(Icons.account_balance_wallet_outlined, size: 20, color: AppPalette.iconPrimary)),
      ],
    );
    if (r != null && mounted) setState(() => _cash = r == 'cash');
  }

  Future<void> _order() async {
    final dest = _dest;
    if (dest == null) return _pickDest();
    if (_quote == null) return;
    setState(() => _sending = true);
    try {
      final o = await _service.createOrder(
        productId: p.id,
        quantity: _quantity,
        inputUnit: _unit,
        address: dest.address ?? 'order_map.point_on_map'.tr(),
        latitude: dest.lat,
        longitude: dest.lon,
        comment: _comment.text.trim(),
        deliveryPayment: _cash ? 'cash' : 'balance',
      );
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => MaterialTrackPage(order: o)));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(getErrorMessage(e))));
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final q = _quote;
    final dest = _dest;
    final problem = _error ?? q?.deliveryProblem;
    const pad = EdgeInsets.symmetric(horizontal: AppSpacing.gutter);
    final warehouse =
        p.latitude == null || p.longitude == null ? null : TaxiPlace(p.latitude!, p.longitude!, p.address);
    return OrderMapScaffold(
      a: warehouse ?? dest ?? TaxiGeo.tashkent,
      b: warehouse == null ? null : dest,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Padding(
          padding: pad,
          child: Row(children: [
            MaterialTypeIcon(p.materialType, size: 44),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(p.title, style: AppTypography.h2, maxLines: 1, overflow: TextOverflow.ellipsis),
                Text(
                  ['${freightSum(p.pricePerUnit)} / ${p.unitLabel}', p.ownerName].whereType<String>().join(' · '),
                  style: AppTypography.subtitle,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ]),
            ),
          ]),
        ),
        const SizedBox(height: 12),
        Padding(
          padding: pad,
          child: Container(
            clipBehavior: Clip.antiAlias,
            decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(AppRadius.lg)),
            child: AddressRow(
              isFrom: false,
              label: 'materials.delivery_address'.tr(),
              value: _locating
                  ? 'materials.locating'.tr()
                  : dest == null
                      ? 'freight.choose_address'.tr()
                      : (dest.address ?? 'materials.current_point'.tr()),
              placeholder: dest == null,
              onTap: _pickDest,
            ),
          ),
        ),
        const SizedBox(height: 8),
        // Miqdor: − 1000 dona +
        Padding(
          padding: pad,
          child: Container(
            padding: const EdgeInsets.fromLTRB(14, 6, 6, 6),
            decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(AppRadius.lg)),
            child: Row(children: [
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('materials.quantity'.tr(), style: AppTypography.bodyMedium),
                  Text(
                    'materials.min_order'
                        .tr(namedArgs: {'count': formatSum(p.minQuantity), 'unit': p.unitLabel}),
                    style: AppTypography.captionS,
                  ),
                ]),
              ),
              IconButton(
                onPressed: () => _step(-1),
                icon: const HIcon(Icons.remove_rounded, color: AppPalette.iconPrimary),
              ),
              SizedBox(
                width: 84,
                child: TextField(
                  controller: _qty,
                  textAlign: TextAlign.center,
                  style: AppTypography.h3,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
                  decoration: const InputDecoration(
                    isCollapsed: true,
                    filled: false,
                    border: InputBorder.none,
                    enabledBorder: InputBorder.none,
                    focusedBorder: InputBorder.none,
                    contentPadding: EdgeInsets.zero,
                    constraints: BoxConstraints(),
                  ),
                ),
              ),
              IconButton(
                onPressed: () => _step(1),
                icon: const HIcon(Icons.add_rounded, color: AppPalette.iconPrimary),
              ),
              InkWell(
                onTap: _canTonnes ? _switchUnit : null,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
                  child: Text(
                    _unit == 'tonne' ? 'material_units.tonne'.tr() : p.unitLabel,
                    style: AppTypography.bodyMMedium
                        .copyWith(color: _canTonnes ? AppPalette.textBrand : AppPalette.textSecondary),
                  ),
                ),
              ),
            ]),
          ),
        ),
        const SizedBox(height: 8),
        if (problem != null)
          Padding(
            padding: pad,
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration:
                  BoxDecoration(color: AppPalette.dangerSubtle, borderRadius: BorderRadius.circular(AppRadius.md)),
              child: Text(problem, style: AppTypography.bodyM.copyWith(color: AppPalette.textDanger)),
            ),
          )
        else if (q != null)
          Padding(
            padding: pad,
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(AppRadius.lg)),
              child: Column(children: [
                Row(children: [
                  TruckPhoto(code: q.vehicleCode, width: 64, height: 44, background: AppPalette.page),
                  const SizedBox(width: AppSpacing.md),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(q.vehicleName ?? DeliveryVehicles.label(q.vehicleCode), style: AppTypography.bodyMMedium),
                      Text(
                        'order_map.weight_trips'.tr(args: [formatSum(q.weightKg), '${q.trips}']),
                        style: AppTypography.captionS,
                      ),
                    ]),
                  ),
                  if (_calculating)
                    const SizedBox(
                        width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: AppPalette.brand)),
                ]),
                const SizedBox(height: 6),
                InfoRow('materials.goods'.tr(), freightSum(q.goodsAmount)),
                InfoRow(
                  q.deliveryDistanceKm == null
                      ? 'materials.delivery'.tr()
                      : '${'materials.delivery'.tr()} · ${q.deliveryDistanceKm!.toStringAsFixed(1)} km',
                  // Точки ещё нет — не «0 so'm», а прочерк
                  q.deliveryDistanceKm == null ? '—' : freightSum(q.deliveryFee),
                ),
                InfoRow('materials.total'.tr(), freightSum(q.total), bold: true),
              ]),
            ),
          )
        else
          const SizedBox(height: 120, child: Center(child: CircularProgressIndicator(color: AppPalette.brand))),
        Padding(
          padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 8, AppSpacing.gutter, 12),
          child: TextField(
            controller: _comment,
            maxLength: 500,
            decoration: InputDecoration(labelText: 'taxi.comment'.tr(), counterText: ''),
          ),
        ),
        Padding(
          padding: pad,
          child: Row(children: [
            PaymentButton(
              cash: _cash,
              label: _cash ? 'taxi.pay_cash'.tr() : 'taxi.pay_balance'.tr(),
              onTap: _pickPayment,
            ),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: AccentButton(
                label: dest == null && !_locating ? 'freight.choose_address'.tr() : 'taxi.order'.tr(),
                loading: _sending,
                onPressed: problem != null || q == null || _locating ? null : _order,
              ),
            ),
          ]),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 8, AppSpacing.gutter, 0),
          child: Text('order_map.goods_wallet_hint'.tr(),
              textAlign: TextAlign.center, style: AppTypography.captionS),
        ),
      ]),
    );
  }
}
