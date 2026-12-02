import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:easy_localization/easy_localization.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:movex_go/core/theme/app_theme.dart';
import 'package:movex_go/core/theme/app_tokens.dart';
import 'package:movex_go/core/widgets/app_logo.dart';
import 'package:movex_go/core/widgets/equipment_type_icon.dart';
import 'package:movex_go/core/widgets/h_icon.dart';
import 'package:movex_go/features/driver/presentation/driver_ui.dart';
import 'package:movex_go/features/requests/presentation/pages/incoming_order_page.dart' show SwipeToAccept;
import 'package:shared_preferences/shared_preferences.dart';

Future<void> _loadAppFonts() async {
  Future<ByteData> fileBytes(String path) async =>
      ByteData.sublistView(await File(path).readAsBytes());

  final inter = FontLoader('Inter')
    ..addFont(fileBytes('assets/fonts/Inter-Regular.ttf'))
    ..addFont(fileBytes('assets/fonts/Inter-Medium.ttf'))
    ..addFont(fileBytes('assets/fonts/Inter-SemiBold.ttf'))
    ..addFont(fileBytes('assets/fonts/Inter-Bold.ttf'));
  await inter.load();

  final montserrat = FontLoader('Montserrat')
    ..addFont(fileBytes('assets/fonts/Montserrat-SemiBold.ttf'))
    ..addFont(fileBytes('assets/fonts/Montserrat-ExtraBold.ttf'));
  await montserrat.load();

  const artifacts = r'C:\Users\Oybek\development\flutter\bin\cache\artifacts\material_fonts';
  final roboto = FontLoader('Roboto')
    ..addFont(fileBytes('$artifacts/roboto-regular.ttf'))
    ..addFont(fileBytes('$artifacts/roboto-medium.ttf'))
    ..addFont(fileBytes('$artifacts/roboto-bold.ttf'));
  await roboto.load();

  final matIcons = FontLoader('MaterialIcons')
    ..addFont(fileBytes('$artifacts/materialicons-regular.otf'));
  await matIcons.load();

  // In flutter_test, any widget style with fontFamily == null (like FilledButton.styleFrom)
  // falls back to Ahem unless we register Roboto/Ahem or style explicitly.
  final ahemFallback = FontLoader('Ahem')
    ..addFont(fileBytes('assets/fonts/Inter-SemiBold.ttf'));
  await ahemFallback.load();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Render MoveX GO Driver Play Store screens', (tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.runAsync(() async {
      await _loadAppFonts();
      await EasyLocalization.ensureInitialized();
      await initializeDateFormatting('uz');
      await initializeDateFormatting('ru');
    });

    const logicalSize = Size(390, 844);
    tester.view.physicalSize = logicalSize * 3;
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);

    final outRoot = Directory(r'C:\Users\Oybek\Desktop\movex\mobile\build\play_raw');
    outRoot.createSync(recursive: true);

    for (final lang in ['uz', 'ru']) {
      final screens = <(String name, Widget child)>[
        ('01_online', _Screen01Online(lang: lang)),
        ('02_incoming', _Screen02Incoming(lang: lang)),
        ('03_active_order', _Screen03ActiveOrder(lang: lang)),
        ('04_orders', _Screen04Orders(lang: lang)),
        ('05_earnings', _Screen05Earnings(lang: lang)),
        ('06_profile', _Screen06Profile(lang: lang)),
      ];

      for (final (name, widget) in screens) {
        final key = GlobalKey();
        await tester.pumpWidget(
          EasyLocalization(
            key: ValueKey('ez_${lang}_$name'),
            supportedLocales: const [Locale('uz'), Locale('ru')],
            path: 'assets/translations',
            fallbackLocale: const Locale('uz'),
            startLocale: Locale(lang),
            saveLocale: false,
            child: Builder(
              builder: (context) => MaterialApp(
                debugShowCheckedModeBanner: false,
                theme: AppTheme.lightTheme,
                locale: Locale(lang),
                supportedLocales: context.supportedLocales,
                localizationsDelegates: context.localizationDelegates,
                home: RepaintBoundary(
                  key: key,
                  child: MediaQuery(
                    data: const MediaQueryData(
                      size: logicalSize,
                      devicePixelRatio: 3.0,
                      padding: EdgeInsets.only(top: 44, bottom: 24),
                    ),
                    child: widget,
                  ),
                ),
              ),
            ),
          ),
        );

        await tester.runAsync(() async {
          await Future.delayed(const Duration(milliseconds: 150));
        });
        await tester.pumpAndSettle();
        // Precache images if any
        await tester.runAsync(() async {
          await Future.delayed(const Duration(milliseconds: 120));
        });
        await tester.pump();

        final boundary = key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
        final image = await tester.runAsync(() => boundary.toImage(pixelRatio: 3.0));
        final byteData = await tester.runAsync(() => image!.toByteData(format: ui.ImageByteFormat.png));
        final outFile = File('${outRoot.path}/${lang}_$name.png');
        await tester.runAsync(() => outFile.writeAsBytes(byteData!.buffer.asUint8List()));
      }
    }
  });
}

/// Tashkent-style light vector street map matching Yandex Maps aesthetics.
class _TashkentMapBackdrop extends StatelessWidget {
  const _TashkentMapBackdrop({this.showRoute = false, this.showPickup = false});

  final bool showRoute;
  final bool showPickup;

  @override
  Widget build(BuildContext context) {
    return CustomPaint(
      painter: _MapPainter(showRoute: showRoute, showPickup: showPickup),
      size: Size.infinite,
    );
  }
}

class _MapPainter extends CustomPainter {
  _MapPainter({required this.showRoute, required this.showPickup});
  final bool showRoute;
  final bool showPickup;

  @override
  void paint(Canvas canvas, Size size) {
    // Soft map base
    canvas.drawRect(Offset.zero & size, Paint()..color = const Color(0xFFF3F4F6));

    // Parks / green zones
    final parkPaint = Paint()..color = const Color(0xFFD7ECD9);
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(size.width * 0.04, size.height * 0.14, 110, 82), const Radius.circular(18)),
      parkPaint,
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(size.width * 0.65, size.height * 0.06, 130, 95), const Radius.circular(24)),
      parkPaint,
    );

    // Building blocks
    final blockPaint = Paint()..color = const Color(0xFFE5E8ED);
    final blocks = [
      Rect.fromLTWH(24, 155, 64, 42),
      Rect.fromLTWH(106, 162, 72, 36),
      Rect.fromLTWH(212, 132, 68, 48),
      Rect.fromLTWH(296, 148, 72, 42),
      Rect.fromLTWH(42, 238, 86, 46),
      Rect.fromLTWH(168, 224, 74, 52),
      Rect.fromLTWH(270, 226, 92, 48),
      Rect.fromLTWH(32, 315, 78, 52),
      Rect.fromLTWH(142, 305, 86, 44),
      Rect.fromLTWH(254, 302, 78, 54),
    ];
    for (final r in blocks) {
      canvas.drawRRect(RRect.fromRectAndRadius(r, const Radius.circular(6)), blockPaint);
    }

    // Secondary streets
    final streetPaint = Paint()
      ..color = Colors.white
      ..strokeWidth = 9
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(Offset(0, size.height * 0.23), Offset(size.width, size.height * 0.19), streetPaint);
    canvas.drawLine(Offset(0, size.height * 0.36), Offset(size.width, size.height * 0.32), streetPaint);
    canvas.drawLine(Offset(size.width * 0.34, 0), Offset(size.width * 0.28, size.height * 0.6), streetPaint);
    canvas.drawLine(Offset(size.width * 0.72, 0), Offset(size.width * 0.78, size.height * 0.6), streetPaint);

    // Major avenue (Chilonzor / Bunyodkor style)
    final aveBorder = Paint()
      ..color = const Color(0xFFE5B84B)
      ..strokeWidth = 17
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    final aveFill = Paint()
      ..color = const Color(0xFFFFE599)
      ..strokeWidth = 13
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    final avePath = Path()
      ..moveTo(-10, size.height * 0.14)
      ..quadraticBezierTo(size.width * 0.45, size.height * 0.24, size.width + 10, size.height * 0.29);
    canvas.drawPath(avePath, aveBorder);
    canvas.drawPath(avePath, aveFill);

    // Canal / river
    final water = Paint()
      ..color = const Color(0xFFBAE0FA)
      ..strokeWidth = 16
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    final riverPath = Path()
      ..moveTo(size.width * 0.85, -10)
      ..quadraticBezierTo(size.width * 0.92, size.height * 0.18, size.width * 0.72, size.height * 0.38);
    canvas.drawPath(riverPath, water);

    final driverPos = Offset(size.width * 0.35, size.height * 0.26);
    final clientPos = Offset(size.width * 0.72, size.height * 0.18);

    if (showRoute) {
      final routePath = Path()
        ..moveTo(driverPos.dx, driverPos.dy)
        ..lineTo(size.width * 0.48, size.height * 0.23)
        ..lineTo(size.width * 0.66, size.height * 0.21)
        ..lineTo(clientPos.dx, clientPos.dy);
      canvas.drawPath(
        routePath,
        Paint()
          ..color = const Color(0xFF316DC8)
          ..strokeWidth = 6
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round
          ..style = PaintingStyle.stroke,
      );
    }

    if (showPickup || showRoute) {
      // Client destination marker
      canvas.drawCircle(clientPos, 24, Paint()..color = const Color(0x33F6C849));
      canvas.drawCircle(clientPos, 11, Paint()..color = Colors.white);
      canvas.drawCircle(clientPos, 8, Paint()..color = const Color(0xFF162438));
    }

    // Driver halo + blue marker
    canvas.drawCircle(driverPos, 48, Paint()..color = const Color(0x1E316DC8));
    canvas.drawCircle(driverPos, 13, Paint()..color = Colors.white);
    canvas.drawCircle(driverPos, 9, Paint()..color = const Color(0xFF316DC8));
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

Widget _bottomNav(int activeIndex) => NavigationBar(
      selectedIndex: activeIndex,
      backgroundColor: AppPalette.surface,
      indicatorColor: Colors.transparent,
      labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
      destinations: [
        NavigationDestination(
          icon: HIcon(Icons.near_me_outlined, color: AppPalette.textSecondary),
          selectedIcon: HIcon(Icons.near_me_rounded, color: AppPalette.brand),
          label: 'driver.tab_home'.tr(),
        ),
        NavigationDestination(
          icon: HIcon(Icons.receipt_long_outlined, color: AppPalette.textSecondary),
          selectedIcon: HIcon(Icons.receipt_long_rounded, color: AppPalette.brand),
          label: 'driver.tab_orders'.tr(),
        ),
        NavigationDestination(
          icon: HIcon(Icons.account_balance_wallet_outlined, color: AppPalette.textSecondary),
          selectedIcon: HIcon(Icons.account_balance_wallet_rounded, color: AppPalette.brand),
          label: 'driver.tab_earnings'.tr(),
        ),
        NavigationDestination(
          icon: HIcon(Icons.person_outline_rounded, color: AppPalette.textSecondary),
          selectedIcon: HIcon(Icons.person_rounded, color: AppPalette.brand),
          label: 'driver.tab_profile'.tr(),
        ),
      ],
    );

class _Screen01Online extends StatelessWidget {
  const _Screen01Online({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    final top = MediaQuery.of(context).padding.top;
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: Stack(
        children: [
          const Positioned.fill(child: _TashkentMapBackdrop()),
          Positioned(
            top: top + 8,
            left: 16,
            right: 16,
            child: Row(
              children: [
                const CircleAvatar(
                  radius: 20,
                  backgroundColor: AppPalette.brand,
                  child: Text('AK', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
                ),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: BoxDecoration(
                    color: AppPalette.surface,
                    borderRadius: BorderRadius.circular(99),
                    boxShadow: AppShadows.xs,
                  ),
                  child: const AppLogo(kind: AppLogoKind.horizontal, height: 20),
                ),
                const Spacer(),
                Material(
                  color: AppPalette.surface,
                  elevation: 2,
                  shadowColor: Colors.black26,
                  borderRadius: BorderRadius.circular(99),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 8,
                          height: 8,
                          decoration: const BoxDecoration(color: AppPalette.textSuccess, shape: BoxShape.circle),
                        ),
                        const SizedBox(width: 6),
                        Text('driver.online'.tr(), style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                const Material(
                  color: AppPalette.surface,
                  shape: CircleBorder(),
                  elevation: 2,
                  shadowColor: Colors.black26,
                  child: SizedBox(
                    width: 40,
                    height: 40,
                    child: HIcon(Icons.notifications_none_rounded, size: 22, color: AppPalette.iconPrimary),
                  ),
                ),
              ],
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                const Padding(
                  padding: EdgeInsets.only(right: 16, bottom: 12),
                  child: Material(
                    color: AppPalette.surface,
                    shape: CircleBorder(),
                    elevation: 2,
                    shadowColor: Colors.black26,
                    child: SizedBox(
                      width: 40,
                      height: 40,
                      child: HIcon(Icons.my_location_rounded, size: 22, color: AppPalette.iconPrimary),
                    ),
                  ),
                ),
                DSheet(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          Container(
                            width: 10,
                            height: 10,
                            decoration: const BoxDecoration(color: AppPalette.textSuccess, shape: BoxShape.circle),
                          ),
                          const SizedBox(width: 8),
                          Expanded(child: Text('driver.waiting_orders'.tr(), style: AppTypography.h2)),
                          DChip(lang == 'ru' ? 'На линии 02:18' : 'Liniyada 02:18'),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(12)),
                        child: Row(
                          children: [
                            const EquipmentTypeIcon('excavator', size: 44),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Komatsu PC200 ${'equipment_types.excavator'.tr()}',
                                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                                  ),
                                  const SizedBox(height: 4),
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                                    decoration: BoxDecoration(
                                      border: Border.all(color: AppPalette.textPrimary),
                                      borderRadius: BorderRadius.circular(4),
                                    ),
                                    child: const Text('01 A 777 AA', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
                                  ),
                                ],
                              ),
                            ),
                            const HIcon(Icons.chevron_right_rounded, color: AppPalette.textSecondary),
                          ],
                        ),
                      ),
                      const SizedBox(height: 8),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(color: AppPalette.page, borderRadius: BorderRadius.circular(12)),
                        child: Row(
                          children: [
                            Container(
                              width: 44,
                              height: 44,
                              decoration: BoxDecoration(color: DChip.blueBg, borderRadius: BorderRadius.circular(10)),
                              child: const HIcon(Icons.local_shipping_outlined, color: AppPalette.brand),
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text('ISUZU NPR 75', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                                  Text(
                                    '01 B 450 DA · ${'driver.delivery_cats_n'.tr(args: ['4'])}',
                                    style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary),
                                  ),
                                ],
                              ),
                            ),
                            const HIcon(Icons.chevron_right_rounded, color: AppPalette.textSecondary),
                          ],
                        ),
                      ),
                      const SizedBox(height: 10),
                      Row(children: [
                        DStat(money(1450000), 'driver.today'.tr()),
                        const SizedBox(width: 8),
                        DStat('3', 'driver.orders_count'.tr()),
                        const SizedBox(width: 8),
                        DStat('2', 'driver.scheduled_short'.tr()),
                      ]),
                      const SizedBox(height: 12),
                      DSecondary('driver.offline'.tr(), tinted: true, onPressed: () {}),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: _bottomNav(0),
    );
  }
}

class _Screen02Incoming extends StatelessWidget {
  const _Screen02Incoming({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppPalette.surface,
      body: Stack(
        children: [
          const Positioned.fill(child: _TashkentMapBackdrop(showRoute: true, showPickup: true)),
          Align(
            alignment: Alignment.bottomCenter,
            child: DSheet(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      const EquipmentTypeIcon('excavator', size: 44),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              '${'equipment_types.excavator'.tr()} · ${'driver.tariff_fast'.tr()}',
                              style: AppTypography.h2,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              '1.8 km · ${'driver.arrive_in'.tr(args: ['12'])}',
                              style: const TextStyle(fontSize: 13, color: AppPalette.textSecondary),
                            ),
                          ],
                        ),
                      ),
                      SizedBox(
                        width: 48,
                        height: 48,
                        child: Stack(
                          alignment: Alignment.center,
                          children: const [
                            CircularProgressIndicator(
                              value: 12 / 15,
                              strokeWidth: 4,
                              color: DChip.warn,
                              backgroundColor: AppPalette.page,
                            ),
                            Text('12', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Text(money(1800000), style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
                      const SizedBox(width: 8),
                      DChip('driver.pay_cash'.tr()),
                    ],
                  ),
                  Text(
                    'driver.you_get'.tr(args: [money(1620000), money(180000)]),
                    style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary),
                  ),
                  const SizedBox(height: 6),
                  Row(children: [
                    Text('driver.client_rating'.tr(), style: const TextStyle(fontSize: 13, color: AppPalette.textSecondary)),
                    const SizedBox(width: 6),
                    const HIcon(Icons.star_rounded, size: 16, color: Color(0xFFF5B400)),
                    const Text('4.9', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                  ]),
                  const SizedBox(height: 12),
                  DAddress(lang == 'ru' ? 'Чиланзарский р-н, 9-й квартал, 12' : 'Chilonzor tumani, 9-kvartal, 12'),
                  const SizedBox(height: 8),
                  DRow('driver.when'.tr(), '${'driver.now'.tr()} · ${'driver.hours_n'.tr(args: ['4'])}'),
                  const SizedBox(height: 12),
                  SwipeToAccept(
                    label: 'driver.swipe_accept'.tr(),
                    busy: false,
                    onAccepted: () {},
                  ),
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton(
                      onPressed: () {},
                      child: Text('driver.decline'.tr(), style: const TextStyle(color: AppPalette.textDanger)),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Screen03ActiveOrder extends StatelessWidget {
  const _Screen03ActiveOrder({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    final top = MediaQuery.of(context).padding.top;
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: Stack(
        children: [
          const Positioned.fill(child: _TashkentMapBackdrop(showRoute: true)),
          Positioned(
            top: top + 8,
            left: 16,
            child: const CircleAvatar(
              backgroundColor: AppPalette.surface,
              child: HIcon(Icons.arrow_back_rounded, color: AppPalette.textPrimary),
            ),
          ),
          Positioned(
            top: top + 8,
            right: 16,
            child: const CircleAvatar(
              backgroundColor: AppPalette.surface,
              child: HIcon(Icons.report_gmailerrorred_rounded, color: AppPalette.textPrimary),
            ),
          ),
          Align(
            alignment: Alignment.bottomCenter,
            child: DSheet(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Container(width: 8, height: 8, decoration: const BoxDecoration(color: AppPalette.brand, shape: BoxShape.circle)),
                      const SizedBox(width: 8),
                      Text('driver.on_the_way'.tr(), style: AppTypography.h2),
                      const Spacer(),
                      DChip('12 ${lang == 'ru' ? 'мин' : 'daq'}', bg: DChip.blueBg, fg: AppPalette.brand),
                    ],
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${'equipment_types.excavator'.tr()} · ${'driver.tariff_fast'.tr()} · ${'driver.hours_n'.tr(args: ['4'])}',
                    style: const TextStyle(fontSize: 13, color: AppPalette.textSecondary),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      const CircleAvatar(
                        radius: 20,
                        backgroundColor: DChip.warn,
                        child: Text('S', style: TextStyle(fontWeight: FontWeight.w700, color: AppPalette.textPrimary)),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Sardorbek Tursunov', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                            Text(
                              '${money(1800000)} · ${'driver.pay_cash'.tr()}',
                              style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary),
                            ),
                          ],
                        ),
                      ),
                      const HIcon(Icons.star_rounded, size: 16, color: Color(0xFFF5B400)),
                      const Text(' 5.0', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(children: [
                    DAction(icon: Icons.call_rounded, label: 'driver.call'.tr(), onTap: () {}),
                    const SizedBox(width: 8),
                    DAction(icon: Icons.chat_bubble_outline_rounded, label: 'driver.message'.tr(), onTap: () {}),
                    const SizedBox(width: 8),
                    DAction(icon: Icons.navigation_rounded, label: 'driver.navigator'.tr(), onTap: () {}, accent: true),
                  ]),
                  const SizedBox(height: 10),
                  DAddress(lang == 'ru' ? 'Юнусабадский р-н, 14-й квартал, 28' : 'Yunusobod tumani, 14-kvartal, 28'),
                  const SizedBox(height: 12),
                  DPrimary('driver.arrived'.tr(), onPressed: () {}),
                  TextButton(
                    onPressed: () {},
                    child: Text('driver.late'.tr()),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _Screen04Orders extends StatelessWidget {
  const _Screen04Orders({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text('driver.tab_orders'.tr(), style: AppTypography.h1),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(4),
              decoration: BoxDecoration(
                color: AppPalette.borderDefault.withValues(alpha: .6),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                children: [
                  for (var i = 0; i < 3; i++)
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 8),
                        decoration: BoxDecoration(
                          color: i == 2 ? AppPalette.surface : Colors.transparent,
                          borderRadius: BorderRadius.circular(9),
                        ),
                        child: Text(
                          ['driver.seg_active'.tr(), 'driver.seg_scheduled'.tr(), 'driver.seg_history'.tr()][i],
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 14,
                            fontWeight: i == 2 ? FontWeight.w600 : FontWeight.w400,
                            color: i == 2 ? AppPalette.textPrimary : AppPalette.textSecondary,
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            _orderCard(
              when: lang == 'ru' ? '1 декабря, 09:30' : '1-dekabr, 09:30',
              type: 'excavator',
              tariff: 'fast',
              hours: 4,
              addr: lang == 'ru' ? 'Чиланзарский р-н, 9-й квартал' : 'Chilonzor tumani, 9-kvartal',
              sum: 1620000,
              cash: true,
            ),
            const SizedBox(height: 10),
            _orderCard(
              when: lang == 'ru' ? '30 ноября, 14:00' : '30-noyabr, 14:00',
              type: 'truck_crane',
              tariff: 'day',
              hours: 8,
              addr: lang == 'ru' ? 'Мирзо-Улугбекский р-н, Буюк Ипак Йули' : 'Mirzo Ulug‘bek tumani, Buyuk Ipak Yo‘li',
              sum: 2160000,
              cash: false,
            ),
            const SizedBox(height: 10),
            _orderCard(
              when: lang == 'ru' ? '29 ноября, 11:00' : '29-noyabr, 11:00',
              type: 'dump_truck',
              tariff: 'econom',
              hours: 3,
              addr: lang == 'ru' ? 'Сергелийский р-н, Янги Сергели' : 'Sergeli tumani, Yangi Sergeli',
              sum: 945000,
              cash: true,
            ),
            const SizedBox(height: 10),
            _orderCard(
              when: lang == 'ru' ? '28 ноября, 10:00' : '28-noyabr, 10:00',
              type: 'front_loader',
              tariff: 'fast',
              hours: 5,
              addr: lang == 'ru' ? 'Яшнабадский р-н, ул. Махтумкули' : 'Yashnobod tumani, Maxtumquli ko‘chasi',
              sum: 1350000,
              cash: false,
            ),
          ],
        ),
      ),
      bottomNavigationBar: _bottomNav(1),
    );
  }

  Widget _orderCard({
    required String when,
    required String type,
    required String tariff,
    required int hours,
    required String addr,
    required double sum,
    required bool cash,
  }) {
    return Material(
      color: AppPalette.surface,
      borderRadius: BorderRadius.circular(16),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(when, style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary))),
                DChip('driver.st_done'.tr(), bg: AppPalette.successSubtle, fg: AppPalette.textSuccess),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                EquipmentTypeIcon(type, size: 36),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${orderTitle(type, tariff)} · ${'driver.hours_n'.tr(args: ['$hours'])}',
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                      ),
                      Text(addr,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: Text(
                    '+${money(sum)}',
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: AppPalette.textSuccess),
                  ),
                ),
                Text(cash ? 'driver.pay_cash'.tr() : 'driver.pay_online'.tr(),
                    style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary)),
                const HIcon(Icons.chevron_right_rounded, size: 18, color: AppPalette.textSecondary),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Screen05Earnings extends StatelessWidget {
  const _Screen05Earnings({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    final bars = <double>[950, 1450, 1100, 1850, 2160, 1620, 1280];
    final maxBar = 2160.0;
    final days = lang == 'ru'
        ? ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
        : ['Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh', 'Ya'];

    return Scaffold(
      backgroundColor: AppPalette.page,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text('driver.tab_earnings'.tr(), style: AppTypography.h1),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(16),
                gradient: const LinearGradient(colors: [Color(0xFF162438), Color(0xFF2A5DAB)]),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('driver.withdrawable_label'.tr(), style: const TextStyle(fontSize: 13, color: Colors.white70)),
                  const SizedBox(height: 2),
                  Text(money(4850000),
                      style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w700, color: Colors.white)),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('driver.balance'.tr(), style: const TextStyle(fontSize: 12, color: Colors.white70)),
                            Text(money(5120000), style: const TextStyle(fontSize: 14, color: Colors.white)),
                          ],
                        ),
                      ),
                      FilledButton(
                        style: FilledButton.styleFrom(
                          backgroundColor: AppPalette.accent,
                          foregroundColor: AppPalette.textPrimary,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          textStyle: const TextStyle(fontFamily: 'Inter', fontWeight: FontWeight.w600),
                        ),
                        onPressed: () {},
                        child: Text('driver.withdraw'.tr()),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            SegmentedButton<int>(
              segments: [
                ButtonSegment(value: 0, label: Text('driver.today'.tr())),
                ButtonSegment(value: 1, label: Text('driver.week'.tr())),
                ButtonSegment(value: 2, label: Text('driver.month'.tr())),
              ],
              selected: const {1},
              showSelectedIcon: false,
              onSelectionChanged: (_) {},
            ),
            const SizedBox(height: 12),
            DCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('driver.period_week'.tr(), style: const TextStyle(fontSize: 13, color: AppPalette.textSecondary)),
                  Text(money(10410000), style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 12),
                  SizedBox(
                    height: 145,
                    child: BarChart(
                      BarChartData(
                        maxY: maxBar * 1.15,
                        gridData: const FlGridData(show: false),
                        borderData: FlBorderData(show: false),
                        barTouchData: BarTouchData(enabled: false),
                        titlesData: FlTitlesData(
                          leftTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                          rightTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                          topTitles: const AxisTitles(sideTitles: SideTitles(showTitles: false)),
                          bottomTitles: AxisTitles(
                            sideTitles: SideTitles(
                              showTitles: true,
                              reservedSize: 22,
                              getTitlesWidget: (v, _) => Text(
                                days[v.toInt()],
                                style: const TextStyle(fontSize: 11, color: AppPalette.textSecondary),
                              ),
                            ),
                          ),
                        ),
                        barGroups: [
                          for (var i = 0; i < bars.length; i++)
                            BarChartGroupData(x: i, barRods: [
                              BarChartRodData(
                                toY: bars[i],
                                width: 24,
                                color: i == 4 ? AppPalette.brand : const Color(0xFFC9DBF2),
                                borderRadius: BorderRadius.circular(6),
                              ),
                            ]),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text('driver.period_stats'.tr(args: ['9', '38']),
                      style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary)),
                ],
              ),
            ),
            const SizedBox(height: 12),
            DCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('driver.transactions'.tr(), style: AppTypography.h3),
                  _tx(lang == 'ru' ? 'Оплата заказа #418' : 'Buyurtma #418 to‘lovi',
                      lang == 'ru' ? '1 дек, 11:20' : '1 dek, 11:20', 1620000, false),
                  _tx(lang == 'ru' ? 'Оплата заказа #412' : 'Buyurtma #412 to‘lovi',
                      lang == 'ru' ? '30 ноя, 18:05' : '30 noy, 18:05', 2160000, false),
                  _tx(lang == 'ru' ? 'Вывод на карту Uzcard' : 'Uzcard kartaga yechish',
                      lang == 'ru' ? '29 ноя, 16:40' : '29 noy, 16:40', 1500000, true),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: _bottomNav(2),
    );
  }

  Widget _tx(String desc, String time, double amt, bool out) => Padding(
        padding: const EdgeInsets.only(top: 12),
        child: Row(
          children: [
            CircleAvatar(
              radius: 18,
              backgroundColor: out ? DChip.blueBg : AppPalette.successSubtle,
              child: HIcon(
                out ? Icons.north_east_rounded : Icons.south_west_rounded,
                size: 18,
                color: out ? AppPalette.brand : AppPalette.textSuccess,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(desc, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
                  Text(time, style: const TextStyle(fontSize: 12, color: AppPalette.textSecondary)),
                ],
              ),
            ),
            Text('${out ? '−' : '+'}${money(amt)}',
                style: TextStyle(fontWeight: FontWeight.w600, color: out ? AppPalette.textPrimary : AppPalette.textSuccess)),
          ],
        ),
      );
}

class _Screen06Profile extends StatelessWidget {
  const _Screen06Profile({required this.lang});
  final String lang;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppPalette.page,
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(color: AppPalette.surface, borderRadius: BorderRadius.circular(16)),
              child: Row(
                children: [
                  const CircleAvatar(
                    radius: 28,
                    backgroundColor: AppPalette.brand,
                    child: Text('AK', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: Colors.white)),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Azizbek Karimov', style: AppTypography.h3),
                        const Text('+998901234567', style: TextStyle(fontSize: 13, color: AppPalette.textSecondary)),
                        const SizedBox(height: 4),
                        Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: BoxDecoration(color: AppPalette.successSubtle, borderRadius: BorderRadius.circular(6)),
                              child: Text('driver.owner_badge'.tr(),
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppPalette.textSuccess)),
                            ),
                            const SizedBox(width: 6),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                              decoration: BoxDecoration(color: DChip.blueBg, borderRadius: BorderRadius.circular(6)),
                              child: Text('driver.doc_approved'.tr(),
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppPalette.brand)),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            _group([
              _item(Icons.construction_rounded, 'driver.my_equipment'.tr()),
              _item(Icons.badge_outlined, 'driver.documents'.tr()),
              _item(Icons.radar_rounded, 'driver.work_area'.tr()),
              _item(Icons.campaign_outlined, 'driver.listings'.tr()),
            ]),
            const SizedBox(height: 12),
            _group([
              _item(Icons.account_balance_wallet_outlined, 'driver.withdraw'.tr()),
              _item(Icons.credit_card_rounded, 'driver.my_cards'.tr()),
              _item(Icons.support_agent_rounded, 'support.title'.tr()),
              _item(Icons.notifications_none_rounded, 'driver.notifications'.tr()),
              _item(Icons.language_rounded, 'driver.settings'.tr()),
            ]),
          ],
        ),
      ),
      bottomNavigationBar: _bottomNav(3),
    );
  }

  Widget _group(List<Widget> items) => Container(
        decoration: BoxDecoration(color: AppPalette.surface, borderRadius: BorderRadius.circular(16)),
        child: Column(children: items),
      );

  Widget _item(IconData icon, String title) => ListTile(
        leading: HIcon(icon, color: AppPalette.iconPrimary),
        title: Text(title, style: const TextStyle(fontSize: 15, color: AppPalette.textPrimary)),
        trailing: const HIcon(Icons.chevron_right_rounded, color: AppPalette.textSecondary),
      );
}
