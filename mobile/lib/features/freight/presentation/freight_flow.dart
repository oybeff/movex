import 'dart:async';

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';
import '../../taxi/data/taxi_geo.dart';
import '../../taxi/presentation/pages/address_pick_page.dart';
import '../../taxi/presentation/widgets/order_map.dart';
import '../../taxi/presentation/widgets/taxi_sheets.dart';
import '../../taxi/presentation/widgets/taxi_ui.dart';
import '../data/freight_api.dart';
import 'freight_track_page.dart';

const kCargoTypes = ['construction', 'furniture', 'appliances', 'food', 'bulk', 'liquid', 'container', 'other'];

/// Кузов не важен — заказ уходит водителям с любым кузовом этой машины.
const kAnyBody = 'any';

String freightSum(num v) => '${formatSum(v)} ${'common.currency'.tr()}';

String bodyName(String? b) => b == null || b == kAnyBody ? 'freight.body_any'.tr() : 'freight.body_$b'.tr();

String _t(num v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(1).replaceAll('.', ',');

double? _num(TextEditingController c) => double.tryParse(c.text.replaceAll(',', '.').trim());

/// «Yuk tashish» одним экраном, как заказ экскаватора: карта с маршрутом,
/// машины карточками, время/кузов/груз/грузчик — шторками, внизу оплата и
/// «Buyurtma berish».
///
/// До 18.12.2026 это были восемь экранов подряд (марка → модель → кузов →
/// груз → маршрут → подтверждение). Шерзодбек: «hamma mashinaga buyurtma
/// berishni shunday qiling, shu tarzda bo'lsin».
///
/// Цены, «свободные рядом» и «влезет ли» считает сервер (`/freight/quote`).
class FreightOrderPage extends StatefulWidget {
  const FreightOrderPage({super.key, required this.from, this.vehicleCode, this.onClosed});

  /// Закрыли экран слежения. Обычный результат push не годится: он
  /// срабатывает уже на pushReplacement, пока заказ только ищется.
  final VoidCallback? onClosed;

  final TaxiPlace from;

  /// Машина выбрана заранее (из «Barcha kategoriyalar»).
  final String? vehicleCode;

  @override
  State<FreightOrderPage> createState() => _FreightOrderPageState();
}

class _FreightOrderPageState extends State<FreightOrderPage> {
  final _api = FreightApi();
  final _kg = TextEditingController();
  final _l = TextEditingController();
  final _w = TextEditingController();
  final _h = TextEditingController();

  late TaxiPlace _from = widget.from;
  TaxiPlace? _to;
  FreightQuote? _q;
  late String? _code = widget.vehicleCode;
  String _body = kAnyBody;
  String _cargo = 'other';
  String _loader = 'none'; // none | hour | day
  int _loaderHours = 1;
  DateTime? _when;
  String? _note;
  bool _cash = true;
  String? _mode;
  int? _hours;
  bool _busy = false;
  bool _failed = false;
  int _seq = 0;

  @override
  void initState() {
    super.initState();
    _load();
    if (_from.address == null) _resolveFrom();
  }

  @override
  void dispose() {
    for (final c in [_kg, _l, _w, _h]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _resolveFrom() async {
    final at = _from;
    final a = await TaxiGeo.addressAt(at);
    if (!mounted || a == null || !identical(at, _from)) return;
    setState(() => _from = at.withAddress(a));
  }

  /// Ответы приходят не по порядку — старый расчёт новый не затирает.
  Future<void> _load() async {
    final seq = ++_seq;
    final to = _to ?? _from;
    try {
      final q = await _api.quote(
        fromLat: _from.lat,
        fromLon: _from.lon,
        toLat: to.lat,
        toLon: to.lon,
        body: _body == kAnyBody ? null : _body,
        weightKg: _num(_kg),
        length: _num(_l),
        width: _num(_w),
        height: _num(_h),
        loader: _loader != 'none',
        loaderMode: _loader == 'none' ? null : _loader,
        loaderHours: _loaderHours,
        mode: _mode,
        hours: _hours,
      );
      if (!mounted || seq != _seq) return;
      setState(() {
        _q = q;
        _failed = false;
        if (_v == null || !_usable(_v!)) {
          _code = _vehicles.where(_usable).firstOrNull?.code ?? _code;
        }
      });
    } catch (_) {
      if (mounted && seq == _seq) setState(() => _failed = true);
    }
  }

  static bool _usable(FreightVehicle v) => v.price != null && v.fits;

  /// Сначала машины с ценой, от малой к большой; без цены — в конце, серые.
  List<FreightVehicle> get _vehicles => [...?_q?.vehicles]..sort((a, b) {
      final pa = _usable(a) ? 0 : 1, pb = _usable(b) ? 0 : 1;
      return pa != pb ? pa - pb : a.capacityKg.compareTo(b.capacityKg);
    });

  FreightVehicle? get _v => _q?.vehicles.where((v) => v.code == _code).firstOrNull;

  void _toast(String m) => ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(m)));

  Future<void> _pick(bool from) async {
    final place = await Navigator.of(context).push<TaxiPlace>(
      MaterialPageRoute(builder: (_) => AddressPickPage(from: from ? _from : (_to ?? _from), forSaving: true)),
    );
    if (place == null || !mounted) return;
    setState(() => from ? _from = place : _to = place);
    _load();
  }

  void _select(FreightVehicle v) {
    if (v.price == null) return _toast('order_map.no_price_hint'.tr(args: [v.name]));
    if (!v.fits) return _toast('${v.name}: ${v.fitProblem ?? 'freight.too_small'.tr()}');
    setState(() {
      _code = v.code;
      if (_body != kAnyBody && !v.bodyTypes.contains(_body)) _body = kAnyBody;
      _mode = null;
      _hours = null;
    });
    _load();
  }

  Future<void> _pickWhen() async {
    final r = await showWhenSheet(context, at: _when, note: _note);
    if (r == null || !mounted) return;
    setState(() {
      _when = r.at;
      _note = r.note;
    });
  }

  Future<void> _pickBody() async {
    final v = _v;
    if (v == null) return;
    final r = await showChoiceSheet(
      context,
      title: 'freight.body'.tr(),
      subtitle: v.name,
      selected: _body,
      items: [
        for (final b in [kAnyBody, ...v.bodyTypes])
          ChoiceItem(b, bodyName(b),
              subtitle: 'freight.body_${b}_hint'.tr(),
              icon: const HIcon(Icons.local_shipping_outlined, size: 20, color: AppPalette.textPrimary)),
      ],
    );
    if (r == null || !mounted) return;
    setState(() => _body = r);
    _load();
  }

  Widget _numField(String label, TextEditingController c, String unit) => TextField(
        controller: c,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
        decoration: InputDecoration(labelText: label, suffixText: unit),
      );

  Future<void> _pickCargo() async {
    final r = await showChoiceSheet(
      context,
      title: 'freight.cargo_type'.tr(),
      subtitle: 'order_map.cargo_hint'.tr(),
      selected: _cargo,
      items: [for (final c in kCargoTypes) ChoiceItem(c, 'freight.cargo_$c'.tr())],
      extra: (_, __) => Column(children: [
        _numField('freight.weight'.tr(), _kg, 'kg'),
        const SizedBox(height: 8),
        Row(children: [
          Expanded(child: _numField('freight.len'.tr(), _l, 'm')),
          const SizedBox(width: 8),
          Expanded(child: _numField('freight.wid'.tr(), _w, 'm')),
          const SizedBox(width: 8),
          Expanded(child: _numField('freight.hei'.tr(), _h, 'm')),
        ]),
      ]),
    );
    if (!mounted) return;
    // Вес мог поменяться, даже если шторку закрыли крестиком
    setState(() => _cargo = r ?? _cargo);
    _load();
  }

  Future<void> _pickLoader() async {
    var hours = _loaderHours;
    final hourFee = _q?.loaderHourFee ?? 0, dayFee = _q?.loaderDayFee ?? 0;
    const icon = HIcon(Icons.person_outline_rounded, size: 20, color: AppPalette.textPrimary);
    final r = await showChoiceSheet(
      context,
      title: 'order_map.loader'.tr(),
      subtitle: 'freight.loader_hint'.tr(),
      selected: _loader,
      items: [
        ChoiceItem('none', 'order_map.loader_none'.tr(), subtitle: 'order_map.loader_none_hint'.tr(), icon: icon),
        ChoiceItem('hour', 'freight.mode_hour'.tr(),
            subtitle: '+${freightSum(hourFee)}/${'taxi.hour_short'.tr()}', icon: icon),
        ChoiceItem('day', 'order_map.loader_day'.tr(), subtitle: '+${freightSum(dayFee)}', icon: icon),
      ],
      extra: (code, set) => code != 'hour'
          ? const SizedBox.shrink()
          : SheetStepper(
              label: 'freight.loader_hours'.tr(),
              value: hours,
              valueText: 'taxi.hours_n'.tr(args: ['$hours']),
              onChanged: (h) => set(() => hours = h),
            ),
    );
    if (r == null || !mounted) return;
    setState(() {
      _loader = r;
      _loaderHours = hours;
    });
    _load();
  }

  Future<void> _pickMode() async {
    final v = _v;
    if (v == null) return;
    var hours = _hours ?? v.hours ?? v.minHours;
    final r = await showChoiceSheet(
      context,
      title: 'freight.pay_by'.tr(),
      subtitle: v.name,
      selected: v.hourly ? 'hour' : 'km',
      items: [
        if (v.pricePerKm != null)
          ChoiceItem('km', 'freight.mode_km'.tr(), subtitle: '${freightSum(v.pricePerKm!)}/km'),
        if (v.pricePerHour != null)
          ChoiceItem('hour', 'freight.mode_hour'.tr(),
              subtitle: '${freightSum(v.pricePerHour!)}/${'taxi.hour_short'.tr()}'),
      ],
      extra: (code, set) => code != 'hour'
          ? const SizedBox.shrink()
          : SheetStepper(
              label: 'taxi.work_time'.tr(),
              value: hours,
              min: v.minHours,
              max: 48,
              valueText: 'taxi.hours_n'.tr(args: ['$hours']),
              onChanged: (h) => set(() => hours = h),
            ),
    );
    if (r == null || !mounted) return;
    setState(() {
      _mode = r;
      _hours = r == 'hour' ? hours : null;
    });
    _load();
  }

  Future<void> _pickPayment() async {
    final r = await showChoiceSheet(
      context,
      title: 'taxi.payment_title'.tr(),
      selected: _cash ? 'cash' : 'balance',
      items: [
        ChoiceItem('cash', 'taxi.pay_cash_full'.tr(),
            subtitle: 'freight.pay_cash'.tr(), icon: const TaxiIcon('cash', size: 22)),
        ChoiceItem('balance', 'taxi.pay_balance'.tr(),
            subtitle: 'taxi.pay_balance_hint'.tr(),
            icon: const HIcon(Icons.account_balance_wallet_outlined, size: 20, color: AppPalette.iconPrimary)),
      ],
    );
    if (r != null && mounted) setState(() => _cash = r == 'cash');
  }

  Future<void> _order() async {
    if (_to == null) return _pick(false);
    final v = _v;
    if (v == null || !_usable(v)) return;
    setState(() => _busy = true);
    try {
      final o = await _api.create({
        'vehicle_code': v.code,
        'body_type': v.bodyTypes.length > 1 ? _body : (v.bodyTypes.firstOrNull ?? kAnyBody),
        'cargo_type': _cargo,
        if (_num(_kg) != null) 'cargo_tonnes': _num(_kg)! / 1000,
        if (_num(_l) != null) 'cargo_length_m': _num(_l),
        if (_num(_w) != null) 'cargo_width_m': _num(_w),
        if (_num(_h) != null) 'cargo_height_m': _num(_h),
        'needs_loader': _loader != 'none',
        if (_loader != 'none') 'loader_mode': _loader,
        if (_loader == 'hour') 'loader_hours': _loaderHours,
        if (_when != null) 'scheduled_at': _when!.toUtc().toIso8601String(),
        if (_note != null) 'cargo_note': _note,
        'from_address': _from.address ?? 'taxi.my_location'.tr(),
        'from_latitude': _from.lat,
        'from_longitude': _from.lon,
        'to_address': _to!.address ?? 'order_map.point_on_map'.tr(),
        'to_latitude': _to!.lat,
        'to_longitude': _to!.lon,
        if (v.hourly) 'hours': v.hours ?? v.minHours,
        'price_mode': v.hourly ? 'hour' : 'km',
        'payment_method': _cash ? 'cash' : 'balance',
      });
      if (!mounted) return;
      final closed = widget.onClosed;
      Navigator.of(context)
          .pushReplacement<void, void>(MaterialPageRoute(builder: (_) => FreightTrackPage(order: o)))
          .then((_) => closed?.call());
    } catch (e) {
      if (mounted) _toast(getErrorMessage(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String get _whenText {
    final w = _when;
    if (w == null) return 'taxi.now'.tr();
    String two(int v) => v.toString().padLeft(2, '0');
    return '${two(w.day)}.${two(w.month)} ${two(w.hour)}:${two(w.minute)}';
  }

  String _vehicleNote(FreightVehicle v) {
    if (v.price == null) return 'order_map.soon'.tr();
    if (!v.fits) return 'freight.too_small'.tr();
    final free = v.freeDrivers > 0 ? ' · ${'freight.free_n'.tr(args: ['${v.freeDrivers}'])}' : '';
    return '${_t(v.tonnes)} t$free';
  }

  @override
  Widget build(BuildContext context) {
    final v = _v;
    final to = _to;
    const pad = EdgeInsets.symmetric(horizontal: AppSpacing.gutter);
    const truck = HIcon(Icons.local_shipping_outlined, size: 20, color: AppPalette.textPrimary);
    final kg = _num(_kg);
    return OrderMapScaffold(
      a: _from,
      b: to,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        SheetTitle(v?.name ?? 'freight.title'.tr()),
        const SizedBox(height: 4),
        Padding(
          padding: pad,
          child: Text(
            to == null || _q == null
                ? 'order_map.choose_truck'.tr()
                : 'freight.route_line'.tr(args: [_t(_q!.distanceKm), '${(_q!.distanceKm * 1.9 + 3).round()}']),
            style: AppTypography.subtitle,
          ),
        ),
        const SizedBox(height: 12),
        Padding(
          padding: pad,
          child: Container(
            clipBehavior: Clip.antiAlias,
            decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(AppRadius.lg)),
            child: Column(children: [
              AddressRow(
                isFrom: true,
                label: 'freight.from'.tr(),
                value: _from.address ?? 'taxi.my_location'.tr(),
                onTap: () => _pick(true),
              ),
              const Divider(height: 1, indent: 50),
              AddressRow(
                isFrom: false,
                label: 'freight.to'.tr(),
                value: to == null ? 'freight.choose_address'.tr() : (to.address ?? 'order_map.point_on_map'.tr()),
                placeholder: to == null,
                onTap: () => _pick(false),
              ),
            ]),
          ),
        ),
        const SizedBox(height: 12),
        if (_q == null)
          SizedBox(
            height: 152,
            child: Center(
              child: _failed
                  ? TextButton(onPressed: _load, child: Text('taxi.retry'.tr()))
                  : const CircularProgressIndicator(color: AppPalette.brand),
            ),
          )
        else
          SizedBox(
            height: 152,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              padding: pad,
              itemCount: _vehicles.length,
              separatorBuilder: (_, __) => const SizedBox(width: AppSpacing.sm),
              itemBuilder: (_, i) {
                final x = _vehicles[i];
                return Opacity(
                  opacity: _usable(x) ? 1 : .5,
                  child: TariffCard(
                    type: '',
                    photo: (bg) => TruckPhoto(iconUrl: x.iconUrl, code: x.code, width: 110, height: 54, background: bg),
                    name: x.name,
                    price: x.price ?? 0,
                    priceText: x.price == null ? 'freight.no_price'.tr() : null,
                    note: _vehicleNote(x),
                    selected: x.code == _code,
                    onTap: () => _select(x),
                  ),
                );
              },
            ),
          ),
        const SizedBox(height: 12),
        Padding(
          padding: pad,
          child: Column(children: [
            Row(children: [
              Expanded(child: OptionPill(icon: 'clock', text: _whenText, onTap: _pickWhen)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: OptionPill(
                  icon: 'orders',
                  text: kg == null
                      ? (_cargo == 'other' ? 'freight.cargo_type'.tr() : 'freight.cargo_$_cargo'.tr())
                      : '${'freight.cargo_$_cargo'.tr()} · ${_t(kg)} kg',
                  onTap: _pickCargo,
                ),
              ),
            ]),
            const SizedBox(height: AppSpacing.sm),
            Row(children: [
              Expanded(
                child: OptionPill(
                  icon: 'profile',
                  text: switch (_loader) {
                    'hour' => '${'order_map.loader'.tr()} · ${'taxi.hours_n'.tr(args: ['$_loaderHours'])}',
                    'day' => '${'order_map.loader'.tr()} · ${'freight.loader_day_short'.tr()}',
                    _ => 'order_map.loader'.tr(),
                  },
                  onTap: _pickLoader,
                ),
              ),
              if (v != null && v.bodyTypes.length > 1) ...[
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: OptionPill(
                    icon: '',
                    leading: truck,
                    text: _body == kAnyBody ? 'order_map.body_any_pill'.tr() : bodyName(_body),
                    onTap: _pickBody,
                  ),
                ),
              ],
            ]),
            if (v != null && (v.modes.length > 1 || v.hourly)) ...[
              const SizedBox(height: AppSpacing.sm),
              OptionPill(
                icon: 'clock',
                text: v.hourly
                    ? '${'freight.mode_hour'.tr()} · ${'taxi.hours_n'.tr(args: ['${v.hours ?? v.minHours}'])}'
                    : 'freight.mode_km'.tr(),
                onTap: _pickMode,
              ),
            ],
          ]),
        ),
        const SizedBox(height: 12),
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
                label: to == null ? 'order_map.where_to'.tr() : 'taxi.order'.tr(),
                loading: _busy,
                onPressed: to != null && (v == null || !_usable(v)) ? null : _order,
              ),
            ),
          ]),
        ),
      ]),
    );
  }
}
