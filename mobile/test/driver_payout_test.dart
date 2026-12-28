import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:movex_go/features/driver/presentation/driver_payout_page.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Все запросы приложения — на локальный сервер теста, каким бы ни был
/// API_BASE_URL: до настоящего сервера тест не доходит никогда.
class _ToLocal extends HttpOverrides {
  _ToLocal(this.port);
  final int port;

  @override
  HttpClient createHttpClient(SecurityContext? context) => super.createHttpClient(context)
    ..connectionFactory = (uri, proxyHost, proxyPort) => Socket.startConnect(InternetAddress.loopbackIPv4, port);
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<void> run(WidgetTester tester, String lang, String status, String shot) async {
    tester.view.physicalSize = const Size(1080, 2400);
    tester.view.devicePixelRatio = 3;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    rootBundle.clear(); // файл переводов из прошлого теста остаётся в кэше
    late HttpServer server;
    final posted = <Map<String, dynamic>>[];
    await tester.runAsync(() async {
      final font = FontLoader('Inter')..addFont(rootBundle.load('assets/fonts/Inter-Regular.ttf'));
      await font.load();
      await EasyLocalization.ensureInitialized();
      await initializeDateFormatting();
      server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      server.listen((r) async {
        final body = await utf8.decoder.bind(r).join();
        Object out = {};
        if (r.uri.path == '/cards/') {
          out = [
            {'id': 3, 'pan': '561468******2876', 'ps': 'uzcard', 'is_default': true},
          ];
        } else if (r.uri.path == '/balance/me') {
          out = {'balance': 500000, 'frozen_balance': 0, 'bonus_balance': 0};
        } else if (r.uri.path == '/payouts/settings') {
          out = {'mode': 'percent', 'fixed': 5000, 'percent': 10, 'min_amount': 50000};
        } else if (r.uri.path == '/payouts/' && r.method == 'POST') {
          posted.add(jsonDecode(body) as Map<String, dynamic>);
          out = {
            'id': 7,
            'amount': 100000,
            'commission': 10000,
            'payout_amount': 90000,
            'status': status,
            'card_masked': '•••• 2876',
            'created_at': '2026-12-28T10:00:00Z',
          };
        }
        r.response.persistentConnection = false; // иначе у клиента висит таймер
        r.response.headers.contentType = ContentType.json;
        r.response.write(jsonEncode(out));
        await r.response.close();
      });
    });
    final before = HttpOverrides.current;
    HttpOverrides.global = _ToLocal(server.port);

    // Ждём появления текста, а не фиксированное время
    Future<void> waitFor(Finder f) async {
      for (var i = 0; i < 100 && f.evaluate().isEmpty; i++) {
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
        await tester.pump(const Duration(milliseconds: 50));
      }
    }

    final key = GlobalKey();
    await tester.pumpWidget(EasyLocalization(
      supportedLocales: const [Locale('uz'), Locale('ru')],
      path: 'assets/translations',
      startLocale: Locale(lang),
      saveLocale: false,
      child: Builder(
        builder: (c) => RepaintBoundary(
          key: key,
          child: MaterialApp(
            locale: c.locale,
            supportedLocales: c.supportedLocales,
            localizationsDelegates: c.localizationDelegates,
            theme: ThemeData(fontFamily: 'Inter'),
            home: const DriverPayoutPage(),
          ),
        ),
      ),
    ));
    final ru = lang == 'ru';
    await waitFor(find.text(ru ? 'На какую карту' : 'Qaysi kartaga'));

    // Скриншоты — только по просьбе: SHOTS=папка flutter test …
    Future<void> snap(String name) async {
      final dir = Platform.environment['SHOTS'];
      if (dir == null) return;
      await tester.runAsync(() async {
        final img = await (key.currentContext!.findRenderObject()! as RenderRepaintBoundary).toImage(pixelRatio: 2);
        final png = await img.toByteData(format: ui.ImageByteFormat.png);
        File('$dir/$name.png').writeAsBytesSync(png!.buffer.asUint8List());
      });
    }

    expect(find.text(ru ? 'На какую карту' : 'Qaysi kartaga'), findsOneWidget);
    await tester.tap(find.text('+100 000'));
    await tester.pump();
    await snap('${shot}_form');
    await tester.tap(find.textContaining(RegExp(ru ? r'Вывести \d' : r'\d.* yechish')));
    await waitFor(find.text(ru ? 'Номер заявки' : 'Ariza raqami'));
    await snap('${shot}_done');

    expect(posted.single['card_id'], 3);
    expect(posted.single.containsKey('card_number'), isFalse);
    final sent = find.text(ru ? 'Деньги отправлены' : 'Pul yuborildi');
    final accepted = find.text(ru ? 'Заявка принята' : 'Ariza qabul qilindi');
    expect(sent, status == 'paid' ? findsOneWidget : findsNothing);
    expect(accepted, status == 'paid' ? findsNothing : findsOneWidget);
    expect(tester.takeException(), isNull);

    HttpOverrides.global = before;
    await tester.runAsync(() => server.close(force: true));
  }

  testWidgets('заявка ждёт админа — не «деньги отправлены» (ru)', (t) => run(t, 'ru', 'pending', 'ru_pending'));
  testWidgets('заявка ждёт админа — не «pul yuborildi» (uz)', (t) => run(t, 'uz', 'pending', 'uz_pending'));
  testWidgets('выплачено сразу — «деньги отправлены»', (t) => run(t, 'ru', 'paid', 'ru_paid'));
}
