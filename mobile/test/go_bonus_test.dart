import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:dio/dio.dart';
import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:movex_go/core/services/push_service.dart';
import 'package:movex_go/core/services/referral_code.dart';
import 'package:movex_go/core/theme/app_theme.dart';
import 'package:movex_go/features/go/data/go_api.dart';
import 'package:movex_go/features/go/presentation/go_gifts_page.dart';
import 'package:movex_go/features/go/presentation/go_history_page.dart';
import 'package:movex_go/features/go/presentation/go_invite.dart';
import 'package:movex_go/features/go/presentation/go_page.dart';
import 'package:movex_go/features/go/presentation/go_rating_page.dart';
import 'package:movex_go/features/go/presentation/go_tasks_page.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Go bonus ekranlari: 360 px telefonda uz/ru da sig'adi, sovg'a bitta
/// oynadan bitta kalit bilan so'raladi, SMS va havola to'g'ri yig'iladi.
final _sent = <RequestOptions>[];

Map<String, dynamic> _summary({bool driver = true}) => {
      'enabled': true, 'audience': driver ? 'driver' : 'client', 'balance': 185, 'month_earned': 64,
      'day_price': 500, 'channel': '@movexgo_uz', 'code': 'ABC2345',
      'link_tg': 'https://movexgo.uz/r/ABC2345?c=tg', 'link_sms': 'https://movexgo.uz/r/ABC2345?c=sms',
      'amounts': {'invite_sms': 5, 'invite_tg': 3}, 'region': null, 'regions': driver ? ['Asaka', 'Marhamat'] : [],
      'min_orders': 1, 'points_per_order': 2, 'tg_linked': false,
      'commission_free_until': driver ? '2027-01-05T12:00:00+05:00' : null, 'priority_until': null,
    };

Map<String, dynamic> _task(String c, String t, int a, {String state = 'open', String lt = 'once', int? p}) => {
      'code': c, 'title': t, 'subtitle': "Taklif qilingan odam ro'yxatdan o'tganda", 'amount': a, 'limit_type': lt,
      'limit_value': 20, 'state': state, 'reject_reason': state == 'rejected' ? "Rasm xira, qaytadan oling" : null,
      'url': null, 'times': 0, 'progress': p, 'goal': p == null ? null : 7,
    };

Object _answer(RequestOptions o) => switch (o.path) {
      '/go/balance' => _summary(),
      '/go/tasks' => [
          _task('invite_sms', 'SMS orqali taklif yuborish', 5, lt: 'day'),
          _task('tg_join', "Telegram kanalga a'zo bo'ling", 5, state: 'done'),
          _task('online_7days', "7 kun ketma-ket onlayn bo'ling", 15, lt: 'week', p: 4),
          _task('sticker', 'Mashinaga MovexGo stikeri', 30, state: 'rejected'),
          _task('profile_full', "Profilni to'liq to'ldiring", 10, state: 'pending'),
        ],
      '/gifts' => [
          for (final (i, t, c, pr, st) in [
            (1, '1 kun komissiyasiz', 'free', 500, null), (2, "AI-92 benzin, 50 000 so'mlik talon", 'fuel', 150, 4),
            (3, 'MovexGo kepkasi', 'clothes', 100, 0)
          ])
            {'id': i, 'title': t, 'description': 'Tavsif', 'image_url': null, 'category': c, 'price_go': pr, 'stock': st,
             'delivery': i == 1 ? 'auto' : 'manual', 'sold_out': st == 0, 'limit_reached': false}
        ],
      '/gifts/my' => [
          {'id': 1, 'title': "AI-92 benzin, 50 000 so'mlik talon", 'price_go': 150, 'status': 'new', 'created_at': '2027-01-02T10:00:00Z'},
          {'id': 2, 'title': 'Kepka', 'price_go': 100, 'status': 'rejected', 'reject_reason': 'Omborda tugagan', 'created_at': '2027-01-02T10:00:00Z'},
        ],
      '/gifts/2/redeem' => {'id': 9, 'title': 'AI-92', 'price_go': 150, 'status': 'new', 'balance': 35, 'created_at': '2027-01-02T10:00:00Z'},
      '/go/history' => [
          {'id': 3, 'amount': -150, 'reason': 'redeem', 'title': 'AI-92', 'who': null, 'created_at': '2027-01-02T10:00:00Z'},
          {'id': 2, 'amount': 5, 'reason': 'invite_sms', 'title': 'SMS orqali taklif yuborish', 'who': 'Aziz K.', 'created_at': '2027-01-02T10:00:00Z'},
        ],
      '/go/leaderboard' => {
          'top': [for (var i = 1; i <= 10; i++) {'place': i, 'name': 'Abdurahmon X.', 'score': 400 - i * 20, 'me': i == 5}],
          'regions': [{'place': 1, 'name': 'Asaka', 'score': 12}, {'place': 2, 'name': 'Marhamat', 'score': 7}],
          'me': {'place': 14, 'score': 64, 'to_top10': 137},
        },
      _ => <String, dynamic>{},
    };

class _Fake implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(RequestOptions o, Stream<Uint8List>? s, Future<void>? c) async {
    _sent.add(o);
    return ResponseBody.fromString(jsonEncode(_answer(o)), 200, headers: {
      'content-type': ['application/json']
    });
  }

  @override
  void close({bool force = false}) {}
}

final _shot = GlobalKey();

Future<void> _show(WidgetTester t, Widget page, String lang) async {
  t.view.physicalSize = const Size(360 * 2, 760 * 2);
  t.view.devicePixelRatio = 2;
  addTearDown(t.view.reset);
  await t.pumpWidget(const SizedBox());
  rootBundle.clear(); // oldingi testdagi tarjima keshda osilib qoladi
  await t.pumpWidget(EasyLocalization(
    key: UniqueKey(),
    supportedLocales: const [Locale('uz'), Locale('ru')],
    path: 'assets/translations',
    fallbackLocale: const Locale('uz'),
    startLocale: Locale(lang),
    saveLocale: false,
    child: Builder(
      builder: (c) => RepaintBoundary(
        key: _shot,
        child: MaterialApp(
          debugShowCheckedModeBanner: false,
          theme: AppTheme.lightTheme,
          locale: c.locale,
          supportedLocales: c.supportedLocales,
          localizationsDelegates: c.localizationDelegates,
          home: page,
        ),
      ),
    ),
  ));
  await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 120)));
  for (var i = 0; i < 10; i++) {
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 15)));
    await t.pump(const Duration(milliseconds: 100));
  }
}

Future<void> _save(WidgetTester t, String name) async {
  final dir = Platform.environment['GO_SHOTS'];
  if (dir == null) return;
  final b = _shot.currentContext!.findRenderObject()! as RenderRepaintBoundary;
  await t.runAsync(() async {
    final img = await b.toImage(pixelRatio: 1.5);
    final png = await img.toByteData(format: ui.ImageByteFormat.png);
    File('$dir/$name.png').writeAsBytesSync(png!.buffer.asUint8List());
  });
}

void main() {
  setUpAll(() async {
    TestWidgetsFlutterBinding.ensureInitialized();
    SharedPreferences.setMockInitialValues({});
    await EasyLocalization.ensureInitialized();
    final inter = FontLoader('Inter');
    for (final f in Directory('assets/fonts').listSync().whereType<File>().where((f) => f.path.contains('Inter'))) {
      inter.addFont(Future.value(ByteData.sublistView(f.readAsBytesSync())));
    }
    await inter.load();
    GoApi.testDio = Dio(BaseOptions(baseUrl: 'http://x'))..httpClientAdapter = _Fake();
  });

  final s = GoSummary(_summary());
  final pages = <String, (Widget Function(), String, String)>{
    'main': (() => const GoPage(), "Hududingizni tanlang", 'Выберите ваш район'),
    'tasks': (() => GoTasksPage(summary: s), "Tekshirilmoqda", 'Проверяется'),
    'gifts': (() => const GoGiftsPage(), "Tugadi", 'Закончилось'),
    'my': (() => const GoMyGiftsPage(), "Kutilmoqda", 'Ожидает'),
    'history': (() => const GoHistoryPage(), "Aziz K.", 'Aziz K.'),
    'rating': (() => GoRatingPage(summary: s), "Mening o'rnim", 'Моё место'),
    'sms': (() => GoSmsPage(summary: s), "SMS yuborish", 'Отправить SMS'),
    'card': (() => const Scaffold(body: SafeArea(child: Padding(padding: EdgeInsets.all(16), child: GoProfileCard()))), "Taklif qilish", 'Пригласить'),
  };
  for (final e in pages.entries) {
    testWidgets('${e.key}: uz va ru, 360 px — sig\'adi', (t) async {
      for (final lang in ['uz', 'ru']) {
        await _show(t, e.value.$1(), lang);
        expect(t.takeException(), isNull);
        expect(find.textContaining(lang == 'uz' ? e.value.$2 : e.value.$3), findsWidgets);
        expect(find.textContaining(RegExp(r'(^|\s)go\.[a-z_]')), findsNothing, reason: 'tarjimasiz kalit');
        expect(find.byType(CircularProgressIndicator), findsNothing);
        await _save(t, '${e.key}_$lang');
      }
      await t.pumpWidget(const SizedBox());
    });
  }

  testWidgets("sovg'a: bitta oyna — bitta kalit, ariza oynasi chiqadi", (t) async {
    await _show(t, const GoGiftsPage(), 'uz');
    await t.ensureVisible(find.textContaining('AI-92'));
    await t.tap(find.textContaining('AI-92'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
    await _save(t, 'gift_sheet');
    _sent.clear();
    await t.tap(find.text('150 Go ga almashtirish'));
    for (var i = 0; i < 12; i++) {
      await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
      await t.pump(const Duration(milliseconds: 100));
    }
    final r = _sent.where((o) => o.path == '/gifts/2/redeem').toList();
    expect(r, hasLength(1));
    expect((r.single.data as Map)['request_key'], matches(RegExp(r'^[0-9a-f]{20}$')));
    expect(find.text('Ariza yuborildi'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
  });

  test('SMS havolasi: bo\'shliq «+» bo\'lib qolmaydi', () {
    final u = goSmsUri('901234567', "Texnika kerakmi? A & B\nhttps://x/r/K?c=sms").toString();
    expect(u, startsWith('sms:+998901234567?body=Texnika%20kerakmi%3F%20A%20%26%20B%0A'));
    expect(u, contains('https%3A%2F%2Fx%2Fr%2FK%3Fc%3Dsms'));
  });

  test('Play referrer: taklif kanali', () {
    expect(ReferralCode.parseChannel('ref=ABC2345&utm_source=referral&ch=sms'), 'sms');
    expect(ReferralCode.parseChannel('ref=ABC2345'), isNull);
    expect(ReferralCode.parseChannel('ch=evil'), isNull);
    expect(ReferralCode.parse('ref=ABC2345&ch=tg'), 'ABC2345');
  });

  test('push «go» Go ekranini ochadi', () => expect(PushService.routeFor({'screen': 'go'}), '/go'));
}
