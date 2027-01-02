import 'dart:async';

import 'package:dio/dio.dart';
import 'package:movex_go/core/services/push_service.dart';
import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:go_router/go_router.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../../core/services/order_service.dart';
import '../../../../core/services/pin_service.dart';
import '../../../../core/services/user_service.dart';
import '../../../../core/theme/app_tokens.dart';
import '../../../../core/widgets/app_logo.dart';
import '../../../listings/presentation/pages/listings_page.dart';
import '../../../settings/presentation/pages/privacy_page.dart';
import '../../../settings/presentation/pages/terms_page.dart';
import '../../data/client_jobs.dart';
import '../../data/card_api.dart';
import '../../data/taxi_service.dart';
import '../widgets/taxi_ui.dart';
import 'help_page.dart';
import 'payment_methods_page.dart';
import 'personal_page.dart';
import 'saved_addresses_page.dart';
import '../../../go/presentation/go_page.dart';
import '../../../promo/presentation/promo_page.dart';
import 'orders_page.dart';
import 'taxi_notifications_page.dart';

/// Профиль клиента — макет «Pr1 · Profil» (клиентский файл, страница
/// «Profil»). В новом дизайне у клиента НЕТ нижнего меню: главная — заказ
/// на весь экран, а всё остальное открывается отсюда.
///
/// Объявления в макете не нарисованы, но остаются в приложении (решение
/// владельца от 12.11.2026) — поэтому лежат в разделе «Asosiy» рядом с
/// заказами. Каталога техники и «Texnika xaritada» здесь больше нет:
/// 23.11.2026 владелец продукта убрал каталог из клиентского приложения —
/// клиент заказывает технику только через тарифный заказ на главной.
class TaxiProfilePage extends StatefulWidget {
  const TaxiProfilePage({super.key});

  @override
  State<TaxiProfilePage> createState() => _TaxiProfilePageState();
}

class _TaxiProfilePageState extends State<TaxiProfilePage> {
  String? _name;
  String? _phone;
  int? _orders;
  int? _hours;
  int? _addresses;
  List<BankCard>? _cards;
  String? _avatar;
  String _version = '';
  Timer? _retry;
  bool? _notifOn; // «Bildirishnomalar · Yoqilgan» как в макете Pr1

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _retry?.cancel();
    super.dispose();
  }

  /// Всё разом, а не по очереди: раньше один зависший запрос держал
  /// остальные, и профиль стоял с «?» и прочерками (Шерзодбек 29.12).
  /// Что не пришло — повторяем само, пока экран открыт.
  Future<void> _load() async {
    _retry?.cancel();
    final ok = await Future.wait([
      _part(() async {
        final u = await UserService().getCurrentUser();
        return () {
          _name = u.fullName;
          _phone = u.phone;
          _avatar = u.avatarUrl;
        };
      }),
      _part(() async {
        final orders = await OrderService().getOrders();
        final jobs = await ClientJob.load();
        return () {
          _orders = orders.length + jobs.length;
          // Часы работы: у тарифных заказов они есть, у посуточных — нет.
          _hours = orders.where((o) => o.status == 'completed').fold<int>(0, (s, o) => s + (o.hours ?? 0));
        };
      }),
      _part(() async {
        final c = await CardApi().list();
        return () => _cards = c;
      }),
      _part(() async {
        final a = await ProfileApi().addresses();
        return () => _addresses = a.length;
      }),
    ]);
    try {
      final st = await Permission.notification.status;
      final info = await PackageInfo.fromPlatform();
      if (mounted) {
        setState(() {
          _notifOn = st.isGranted;
          _version = info.version;
        });
      }
    } catch (_) {}
    if (mounted && ok.contains(false)) {
      _retry?.cancel();
      _retry = Timer(const Duration(seconds: 5), () {
        if (mounted) _load();
      });
    }
  }

  /// false — только обрыв связи; на ошибку сервера повтор не поможет.
  Future<bool> _part(Future<VoidCallback> Function() load) async {
    try {
      final apply = await load();
      if (mounted) setState(apply);
      return true;
    } on DioException catch (e) {
      return e.response != null;
    } catch (_) {
      return true;
    }
  }

  void _open(Widget page) =>
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));

  /// M1: «Kuzatish» и «Qayta buyurtma» решает главная — отдаём ей.
  Future<void> _openOrders() async {
    final nav = await Navigator.of(context).push<TaxiNav>(
      MaterialPageRoute(builder: (_) => const OrdersPage()),
    );
    if (nav != null && mounted) Navigator.of(context).pop(nav);
  }

  String get _initials {
    final parts = (_name ?? '').split(' ').where((p) => p.isNotEmpty).take(2);
    final s = parts.map((p) => p[0].toUpperCase()).join();
    return s.isEmpty ? '?' : s;
  }

  String get _phoneText {
    final d = (_phone ?? '').replaceAll(RegExp(r'\D'), '');
    if (d.length != 12) return _phone ?? '';
    return '+${d.substring(0, 3)} ${d.substring(3, 5)} ${d.substring(5, 8)} '
        '${d.substring(8, 10)} ${d.substring(10)}';
  }

  /// Pr5 · Ilova tili. Узбекская кириллица в макете есть, но перевода на
  /// неё в приложении нет — показываем только реальные языки.
  Future<void> _language() async {
    var picked = context.locale.languageCode;
    final code = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppPalette.surface,
      barrierColor: const Color(0x730B1220),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, set) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 8, AppSpacing.gutter, 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Center(
                  child: Container(
                    width: 40,
                    height: 4,
                    decoration: BoxDecoration(color: const Color(0xFFD3D8DF), borderRadius: BorderRadius.circular(2)),
                  ),
                ),
                const SizedBox(height: 12),
                Text('taxi.app_language'.tr(), style: AppTypography.h2),
                const SizedBox(height: 12),
                for (final (c, name, sub) in const [
                  ('uz', "O'zbekcha", 'Lotin yozuvi'),
                  ('ru', 'Русский', 'Русский язык'),
                ]) ...[
                  GestureDetector(
                    onTap: () => set(() => picked = c),
                    child: Container(
                      height: 60,
                      padding: const EdgeInsets.only(left: 12, right: 14),
                      decoration: BoxDecoration(
                        color: picked == c ? AppPalette.brandSubtle : Colors.transparent,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                      ),
                      child: Row(
                        children: [
                          Container(
                            width: 40,
                            height: 40,
                            decoration: BoxDecoration(
                              color: picked == c ? AppPalette.surface : AppPalette.page,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            alignment: Alignment.center,
                            child: const TaxiIcon('globe', size: 24),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(name, style: AppTypography.bodyMedium),
                                Text(sub, style: AppTypography.captionS.copyWith(fontSize: 13, height: 18 / 13)),
                              ],
                            ),
                          ),
                          picked == c
                              ? const TaxiIcon('radio_on', size: 22)
                              : Container(
                                  width: 22,
                                  height: 22,
                                  decoration: BoxDecoration(
                                    color: AppPalette.surface,
                                    shape: BoxShape.circle,
                                    border: Border.all(color: const Color(0xFFC9D0D9), width: 2),
                                  ),
                                ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                ],
                ElevatedButton(
                  onPressed: () => Navigator.of(ctx).pop(picked),
                  child: Text('taxi.save'.tr()),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (code == null || !mounted || code == context.locale.languageCode) return;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('selected_language', code);
    await UserService().setLanguage(code);
    if (!mounted) return;
    await context.setLocale(Locale(code));
  }

  /// Pr6 · Chiqishni tasdiqlash.
  Future<void> _logout() async {
    final ok = await showDialog<bool>(
      context: context,
      barrierColor: const Color(0x730B1220),
      builder: (ctx) => Dialog(
        backgroundColor: AppPalette.surface,
        insetPadding: const EdgeInsets.symmetric(horizontal: 32),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.xl)),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 24, 20, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 56,
                  height: 56,
                  decoration: const BoxDecoration(color: AppPalette.dangerSubtle, shape: BoxShape.circle),
                  alignment: Alignment.center,
                  child: const TaxiIcon('logout', size: 28),
                ),
              ),
              const SizedBox(height: 10),
              Text('taxi.logout_title'.tr(), textAlign: TextAlign.center, style: AppTypography.h3),
              const SizedBox(height: 10),
              Text('taxi.logout_body'.tr(), textAlign: TextAlign.center, style: AppTypography.subtitle),
              const SizedBox(height: 16),
              SizedBox(
                height: AppSpacing.buttonHeight,
                child: TextButton(
                  onPressed: () => Navigator.pop(ctx, true),
                  style: TextButton.styleFrom(
                    backgroundColor: AppPalette.brandSubtle,
                    foregroundColor: AppPalette.textDanger,
                    textStyle: AppTypography.buttonLarge,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.lg)),
                  ),
                  child: Text('settings.logout'.tr()),
                ),
              ),
              const SizedBox(height: 10),
              SizedBox(
                height: AppSpacing.buttonHeight,
                child: TextButton(
                  onPressed: () => Navigator.pop(ctx, false),
                  style: TextButton.styleFrom(
                    foregroundColor: AppPalette.textBrand,
                    textStyle: AppTypography.buttonLarge,
                  ),
                  child: Text('taxi.cancel'.tr()),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    if (ok != true) return;
    await PushService.instance.unregister();
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('token');
    await prefs.remove('role');
    // PIN тоже стирается: иначе следующего человека на этом телефоне
    // встретил бы код прежнего.
    await PinService.resetOnLogout();
    if (!mounted) return;
    context.go('/');
  }

  Future<void> _push(Widget page) async {
    await Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
    _load();
  }

  Widget _stat(String value, String label) => Expanded(
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          decoration: BoxDecoration(color: AppPalette.surface, borderRadius: BorderRadius.circular(AppRadius.lg)),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(
                  value,
                  style: const TextStyle(
                    fontFamily: AppTypography.fontFamily,
                    fontSize: 20,
                    height: 26 / 20,
                    fontWeight: FontWeight.w700,
                    color: AppPalette.textPrimary,
                  ),
                ),
              ),
              const SizedBox(height: 2),
              Text(label, maxLines: 1, overflow: TextOverflow.ellipsis,
                  style: AppTypography.captionS.copyWith(fontSize: 13, height: 18 / 13)),
            ],
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final lang = context.locale.languageCode == 'ru' ? 'Русский' : "O'zbekcha";
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TaxiPageHeader(title: 'profile.title'.tr()),
            Expanded(
              child: ListView(
                padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 8, AppSpacing.gutter, 24),
                children: [
                  Container(
                    padding: const EdgeInsets.fromLTRB(16, 16, 12, 16),
                    decoration:
                        BoxDecoration(color: AppPalette.surface, borderRadius: BorderRadius.circular(AppRadius.lg)),
                    child: Row(
                      children: [
                        ProfileAvatar(size: 60, initials: _initials, url: _avatar),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(_name ?? '', style: AppTypography.h3, maxLines: 1, overflow: TextOverflow.ellipsis),
                              const SizedBox(height: 2),
                              Text(_phoneText, style: AppTypography.subtitle),
                            ],
                          ),
                        ),
                        TaxiRoundButton(icon: 'edit_brand', onTap: () => _push(const PersonalPage())),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  Row(
                    children: [
                      _stat(_orders?.toString() ?? '—', 'profile.stat_orders'.tr()),
                      const SizedBox(width: 10),
                      _stat(_hours?.toString() ?? '—', 'profile.stat_hours'.tr()),
                      const SizedBox(width: 10),
                      _stat(_cards?.length.toString() ?? '—', 'taxi.stat_cards'.tr()),
                    ],
                  ),
                  const SizedBox(height: 20),
                  const GoProfileCard(),
                  // Sovrinli o'yin (Шерзодбек 08.12.2026)
                  PromoBanner(isDriver: false, onTap: () => _push(const PromoPage())),
                  const SizedBox(height: 20),
                  GroupLabel('profile.section_main'.tr()),
                  const SizedBox(height: 8),
                  MenuCard(children: [
                    MenuRow(icon: 'orders', title: 'profile.my_orders'.tr(), value: _orders?.toString(), onTap: _openOrders),
                    MenuRow(
                      icon: 'menu_card',
                      title: 'taxi.payment_methods'.tr(),
                      value: (_cards ?? const <BankCard>[]).where((c) => c.isDefault).firstOrNull?.label ??
                          (_cards ?? const <BankCard>[]).firstOrNull?.label ??
                          (_cards == null ? null : 'taxi.pay_cash'.tr()),
                      onTap: () => _push(const PaymentMethodsPage()),
                    ),
                    MenuRow(
                      icon: 'menu_pin',
                      title: 'taxi.saved_addresses'.tr(),
                      value: _addresses?.toString(),
                      onTap: () => _push(const SavedAddressesPage()),
                    ),
                    MenuRow(iconData: Icons.campaign_outlined, title: 'client.listings'.tr(),
                        onTap: () => _open(const ListingsPage())),
                  ]),
                  const SizedBox(height: 20),
                  GroupLabel('profile.section_settings'.tr()),
                  const SizedBox(height: 8),
                  MenuCard(children: [
                    MenuRow(
                      icon: 'menu_bell',
                      title: 'notifications.title'.tr(),
                      value: _notifOn == null ? null : (_notifOn! ? 'taxi.notif_on'.tr() : 'taxi.notif_off'.tr()),
                      onTap: () => _push(const TaxiNotificationsPage()),
                    ),
                    MenuRow(icon: 'menu_globe', title: 'settings.language'.tr(), value: lang, onTap: _language),
                    MenuRow(icon: 'menu_help', title: 'profile.help'.tr(), onTap: () => _open(const HelpPage())),
                  ]),
                  const SizedBox(height: 20),
                  GroupLabel('profile.section_docs'.tr()),
                  const SizedBox(height: 8),
                  MenuCard(children: [
                    MenuRow(icon: 'menu_doc', title: 'settings.terms'.tr(), onTap: () => _open(const TermsPage())),
                    MenuRow(icon: 'menu_shield', title: 'settings.privacy_policy'.tr(),
                        onTap: () => _open(const PrivacyPage())),
                  ]),
                  const SizedBox(height: 20),
                  MenuCard(children: [
                    MenuRow(
                      icon: 'menu_logout',
                      iconBg: AppPalette.dangerSubtle,
                      title: 'settings.logout'.tr(),
                      color: AppPalette.textDanger,
                      chevron: false,
                      onTap: _logout,
                    ),
                  ]),
                  const SizedBox(height: 24),
                  const Center(
                    child: AppLogo(
                      kind: AppLogoKind.vertical,
                      height: 56,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'MoveX GO · ${'profile.version'.tr()} $_version',
                    textAlign: TextAlign.center,
                    style: AppTypography.captionS,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
