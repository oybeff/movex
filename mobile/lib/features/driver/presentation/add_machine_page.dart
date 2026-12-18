import 'package:dio/dio.dart';
import 'package:easy_localization/easy_localization.dart';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../../../core/constants/equipment_types.dart';
import '../../../core/constants/material_types.dart';
import '../../../core/models/material_model.dart';
import '../../../core/network/dio_client.dart';
import '../../../core/services/equipment_catalog.dart';
import '../../../core/services/equipment_service.dart';
import '../../../core/services/material_service.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';
import '../../taxi/data/taxi_geo.dart';
import '../../taxi/presentation/widgets/taxi_ui.dart';
import 'delivery_setup_page.dart';
import 'driver_ui.dart';

/// «Texnika qo'shish»: ВСЕ машины одним списком с фото — и грузовики
/// (Damas … HOWO), и спецтехника. Выбрал — открывается анкета именно
/// этого типа (Шерзодбек 18.12.2026: «bu yerda hamma texnikalar chiqsin va
/// qaysi texnikani tanlasa shunga qarab so'rovnoma bersin»).
///
/// Возвращает `true`, если машина добавлена.
class AddMachinePage extends StatefulWidget {
  const AddMachinePage({super.key});

  @override
  State<AddMachinePage> createState() => _AddMachinePageState();
}

class _AddMachinePageState extends State<AddMachinePage> {
  List<DeliveryVehicleModel> _trucks = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final lang = context.locale.languageCode;
    if (EquipmentCatalog.types.isEmpty) await EquipmentCatalog.load(lang);
    try {
      _trucks = await MaterialService().getVehicles();
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  /// Типы из админки (новые появляются сами), иначе — зашитый список.
  /// «Boshqa texnika» всегда последняя.
  List<String> get _types {
    final all = EquipmentCatalog.types.isEmpty
        ? [...EquipmentTypes.codes]
        : [for (final t in EquipmentCatalog.types) t.code];
    all.remove(EquipmentTypes.fallback);
    return [...all, EquipmentTypes.fallback];
  }

  Future<void> _open(Widget page) async {
    final added = await Navigator.of(context).push<bool>(MaterialPageRoute(builder: (_) => page));
    if (added == true && mounted) Navigator.of(context).pop(true);
  }

  Widget _tile(String name, Widget photo, VoidCallback onTap) => Material(
        color: AppPalette.surface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        child: InkWell(
          borderRadius: BorderRadius.circular(AppRadius.lg),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(6, 10, 6, 8),
            child: Column(children: [
              Expanded(child: Center(child: photo)),
              const SizedBox(height: 4),
              SizedBox(
                height: 32,
                child: Center(
                  child: Text(name,
                      textAlign: TextAlign.center,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12, height: 16 / 12, fontWeight: FontWeight.w500)),
                ),
              ),
            ]),
          ),
        ),
      );

  Widget _grid(List<Widget> tiles) => GridView.count(
        crossAxisCount: 3,
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        mainAxisSpacing: 8,
        crossAxisSpacing: 8,
        childAspectRatio: 1.02,
        children: tiles,
      );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppPalette.page,
      appBar: AppBar(
        backgroundColor: AppPalette.page,
        elevation: 0,
        title: Text('equipment.add'.tr(), style: AppTypography.h3),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppPalette.brand))
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
              children: [
                Text('add_machine.which'.tr(), style: AppTypography.h2),
                const SizedBox(height: 4),
                Text('add_machine.which_hint'.tr(), style: AppTypography.subtitle),
                if (_trucks.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  Text('add_machine.trucks'.tr(), style: AppTypography.h3),
                  const SizedBox(height: 8),
                  _grid([
                    for (final v in _trucks)
                      _tile(
                        v.name ?? DeliveryVehicles.label(v.code),
                        TruckPhoto(iconUrl: v.iconUrl, code: v.code, width: 84, height: 54, background: Colors.white),
                        () => _open(DeliverySetupPage(vehicleCode: v.code)),
                      ),
                  ]),
                ],
                const SizedBox(height: 16),
                Text('add_machine.special'.tr(), style: AppTypography.h3),
                const SizedBox(height: 8),
                _grid([
                  for (final t in _types)
                    _tile(
                      EquipmentTypes.label(t),
                      EquipmentPhoto(t, width: 84, height: 54, background: Colors.white),
                      () => _open(EquipmentFormPage(type: t)),
                    ),
                ]),
              ],
            ),
    );
  }
}

/// Анкета одного типа. Вопросы приходят с сервера (`/equipment/spec-fields`,
/// backend/app/core/equipment_specs.py) — новый вопрос не требует новой версии.
class EquipmentFormPage extends StatefulWidget {
  const EquipmentFormPage({super.key, required this.type});

  final String type;

  @override
  State<EquipmentFormPage> createState() => _EquipmentFormPageState();
}

class _EquipmentFormPageState extends State<EquipmentFormPage> {
  final Dio _dio = DioClient.create();
  final _price = TextEditingController();
  final Map<String, TextEditingController> _text = {};
  final Map<String, String> _choice = {};
  final Map<String, GlobalKey> _keys = {};
  final List<({String name, Uint8List bytes})> _photos = [];
  List<Map<String, dynamic>> _fields = const [];
  Map<String, String> _errors = {};
  bool _loading = true;
  bool _failed = false;
  bool _busy = false;

  String get _lang => context.locale.languageCode == 'ru' ? 'ru' : 'uz';

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _price.dispose();
    for (final c in _text.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _failed = false;
    });
    try {
      final r = await _dio.get('/equipment/spec-fields', queryParameters: {'type': widget.type});
      final fields = [for (final f in (r.data as List)) (f as Map).cast<String, dynamic>()];
      for (final f in fields) {
        final key = f['key'] as String;
        _keys[key] = GlobalKey();
        if (f['kind'] != 'choice') _text.putIfAbsent(key, TextEditingController.new);
      }
      _keys['price'] = GlobalKey();
      if (mounted) setState(() => _fields = fields);
    } catch (_) {
      _failed = true;
    }
    if (mounted) setState(() => _loading = false);
  }

  static double? _num(String s) => double.tryParse(s.replaceAll(' ', '').replaceAll(',', '.'));

  Map<String, String> _validate() {
    final out = <String, String>{};
    for (final f in _fields) {
      final key = f['key'] as String;
      final required = f['required'] == true;
      if (f['kind'] == 'choice') {
        if (required && _choice[key] == null) out[key] = 'add_machine.choose'.tr();
        continue;
      }
      final v = _text[key]!.text.trim();
      if (v.isEmpty) {
        if (required) out[key] = 'errors.required_field'.tr();
        continue;
      }
      if (f['kind'] == 'number') {
        final n = _num(v);
        final lo = (f['min'] as num).toDouble();
        final hi = key == 'year' ? DateTime.now().year.toDouble() : (f['max'] as num).toDouble();
        if (n == null || n < lo || n > hi) {
          String s(double x) => x == x.roundToDouble() ? x.toStringAsFixed(0) : '$x';
          out[key] = 'add_machine.range'.tr(args: [s(lo), s(hi)]);
        }
      }
    }
    if ((_num(_price.text) ?? 0) <= 0) out['price'] = 'errors.required_field'.tr();
    return out;
  }

  Future<void> _save() async {
    final errors = _validate();
    setState(() => _errors = errors);
    if (errors.isNotEmpty) {
      // К первой ошибке: кнопка внизу, а пустое поле могло остаться сверху
      final first = [..._fields.map((f) => f['key'] as String), 'price'].firstWhere(errors.containsKey);
      final ctx = _keys[first]?.currentContext;
      if (ctx != null) {
        Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 300), alignment: .2);
      }
      return;
    }
    setState(() => _busy = true);
    try {
      final here = await TaxiGeo.current();
      final columns = <String, dynamic>{}, specs = <String, dynamic>{};
      for (final f in _fields) {
        final key = f['key'] as String;
        dynamic v = f['kind'] == 'choice' ? _choice[key] : _text[key]!.text.trim();
        if (v == null || v == '') continue;
        if (f['kind'] == 'number') v = _num(v as String);
        if (f['column'] != null) {
          columns[f['column'] as String] = f['kind'] == 'number'
              ? (v as double).round()
              : (key == 'plate_number' ? (v as String).toUpperCase() : v);
        } else {
          specs[key] = v;
        }
      }
      // Марка и модель вместе: «JCB JS220» — так технику видит клиент
      final brand = _fields.where((f) => f['key'] == 'brand').firstOrNull;
      if (brand != null && _choice['brand'] != null && _choice['brand'] != 'other') {
        final name = _optionName(brand, _choice['brand']!);
        final model = columns['model'] as String? ?? '';
        if (!model.toLowerCase().startsWith(name.toLowerCase())) columns['model'] = '$name $model'.trim();
      }
      final price = _num(_price.text)!;
      final r = await _dio.post('/equipment/', data: {
        'type': widget.type,
        ...columns,
        if (specs.isNotEmpty) 'specs': specs,
        'price_per_hour': price.toStringAsFixed(0),
        'price_per_day': (price * 8).toStringAsFixed(0),
        'latitude': here.lat.toStringAsFixed(6),
        'longitude': here.lon.toStringAsFixed(6),
        'status': 'available',
        'available': true,
      });
      final id = (r.data as Map)['id'] as int;
      var failedPhotos = 0;
      for (var i = 0; i < _photos.length; i++) {
        try {
          await EquipmentService().uploadEquipmentPhoto(
              equipmentId: id, bytes: _photos[i].bytes, fileName: _photos[i].name, isPrimary: i == 0);
        } catch (_) {
          failedPhotos++;
        }
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(failedPhotos == 0 ? 'equipment.created'.tr() : 'add_machine.photos_failed'.tr()),
      ));
      Navigator.of(context).pop(true);
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(getErrorMessage(e))));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _addPhoto() async {
    if (_photos.length >= 6) return;
    try {
      final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 1600, imageQuality: 82);
      if (f == null) return;
      final bytes = await f.readAsBytes();
      if (mounted) setState(() => _photos.add((name: f.name, bytes: bytes)));
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('listings.photo_pick_failed'.tr())));
      }
    }
  }

  String _optionName(Map<String, dynamic> f, String code) => (f['options'] as List)
      .cast<Map>()
      .firstWhere((o) => o['code'] == code, orElse: () => {_lang: code})[_lang] as String;

  Widget _errorText(String key) => _errors[key] == null
      ? const SizedBox.shrink()
      : Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(_errors[key]!, style: AppTypography.captionS.copyWith(color: AppPalette.textDanger)),
        );

  Widget _label(String t, bool required) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Text.rich(TextSpan(
          text: t,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          children: [if (required) const TextSpan(text: ' *', style: TextStyle(color: AppPalette.textDanger))],
        )),
      );

  InputDecoration _deco(String? unit, {String? hint}) => InputDecoration(
        hintText: hint,
        suffixText: unit,
        filled: true,
        fillColor: AppPalette.surface,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
      );

  Widget _field(Map<String, dynamic> f) {
    final key = f['key'] as String;
    final required = f['required'] == true;
    final unit = f['unit_$_lang'] as String?;
    return Padding(
      key: _keys[key],
      padding: const EdgeInsets.only(top: 18),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        _label(f[_lang] as String, required),
        if (f['kind'] == 'choice')
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final o in (f['options'] as List).cast<Map>())
              ChoiceChip(
                label: Text(o[_lang] as String),
                selected: _choice[key] == o['code'],
                showCheckmark: false,
                onSelected: (_) => setState(() {
                  _choice[key] = o['code'] as String;
                  _errors.remove(key);
                }),
                selectedColor: AppPalette.brandSubtle,
                backgroundColor: AppPalette.surface,
                labelStyle: TextStyle(
                    color: _choice[key] == o['code'] ? AppPalette.brand : AppPalette.textPrimary,
                    fontWeight: FontWeight.w500),
                side: BorderSide(color: _choice[key] == o['code'] ? AppPalette.brand : AppPalette.borderDefault),
              ),
          ])
        else
          TextField(
            controller: _text[key],
            onChanged: (_) {
              if (_errors.containsKey(key)) setState(() => _errors.remove(key));
            },
            textCapitalization: key == 'plate_number' ? TextCapitalization.characters : TextCapitalization.sentences,
            keyboardType:
                f['kind'] == 'number' ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.text,
            inputFormatters: [
              if (f['kind'] == 'number') FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
              LengthLimitingTextInputFormatter(key == 'plate_number' ? 20 : 60),
            ],
            decoration: _deco(unit == null || unit.isEmpty ? null : unit,
                hint: switch (key) { 'plate_number' => '01 A 777 BA', 'year' => '2019', _ => null }),
          ),
        _errorText(key),
      ]),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppPalette.page,
      appBar: AppBar(
        backgroundColor: AppPalette.page,
        elevation: 0,
        title: Text(EquipmentTypes.label(widget.type), style: AppTypography.h3),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppPalette.brand))
          : _failed
              ? Center(child: TextButton(onPressed: _load, child: Text('taxi.retry'.tr())))
              // Не ListView: к полю с ошибкой вне экрана иначе не прокрутить
              : SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Center(child: EquipmentPhoto(widget.type, width: 150, height: 96, background: AppPalette.page)),
                    for (final f in _fields) _field(f),
                    Padding(
                      key: _keys['price'],
                      padding: const EdgeInsets.only(top: 18),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        _label('equipment.price_per_hour'.tr(), true),
                        TextField(
                          controller: _price,
                          onChanged: (_) {
                            if (_errors.containsKey('price')) setState(() => _errors.remove('price'));
                          },
                          keyboardType: TextInputType.number,
                          inputFormatters: [
                            FilteringTextInputFormatter.digitsOnly,
                            LengthLimitingTextInputFormatter(7),
                          ],
                          decoration: _deco('common.currency'.tr(), hint: '400000'),
                        ),
                        _errorText('price'),
                        const SizedBox(height: 6),
                        Text('driver.price_hour_hint'.tr(), style: AppTypography.captionS),
                      ]),
                    ),
                    const SizedBox(height: 18),
                    _label('equipment.photos'.tr(), false),
                    SizedBox(
                      height: 84,
                      child: ListView(scrollDirection: Axis.horizontal, children: [
                        for (var i = 0; i < _photos.length; i++)
                          Padding(
                            padding: const EdgeInsets.only(right: 8),
                            child: GestureDetector(
                              onTap: () => setState(() => _photos.removeAt(i)),
                              child: Stack(children: [
                                ClipRRect(
                                  borderRadius: BorderRadius.circular(12),
                                  child: Image.memory(_photos[i].bytes, width: 84, height: 84, fit: BoxFit.cover),
                                ),
                                const Positioned(
                                  top: 4,
                                  right: 4,
                                  child: CircleAvatar(
                                    radius: 10,
                                    backgroundColor: Colors.black54,
                                    child: HIcon(Icons.close, size: 12, color: Colors.white),
                                  ),
                                ),
                              ]),
                            ),
                          ),
                        if (_photos.length < 6)
                          Material(
                            color: AppPalette.surface,
                            borderRadius: BorderRadius.circular(12),
                            child: InkWell(
                              borderRadius: BorderRadius.circular(12),
                              onTap: _addPhoto,
                              child: const SizedBox(
                                width: 84,
                                height: 84,
                                child: HIcon(Icons.add_a_photo_outlined, color: AppPalette.iconSecondary),
                              ),
                            ),
                          ),
                      ]),
                    ),
                  ]),
                ),
      bottomNavigationBar: _loading || _failed
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                child: DPrimary('equipment.save'.tr(), busy: _busy, onPressed: _busy ? null : _save),
              ),
            ),
    );
  }
}
