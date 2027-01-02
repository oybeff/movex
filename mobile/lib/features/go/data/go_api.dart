import 'dart:io' show Platform;
import 'dart:math';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/network/dio_client.dart';

int _i(Object? v) => (v as num?)?.toInt() ?? 0;
DateTime? _d(Object? v) => v == null ? null : DateTime.tryParse('$v')?.toLocal();

/// Go bonus (Шерзодбек 31.12.2026): `/go/*` va `/gifts/*`, backend go_service.py.
/// Ball FAQAT serverda hisoblanadi: ilova narx va kursni o'zida saqlamaydi.
class GoSummary {
  GoSummary(Map j)
    : enabled = j['enabled'] == true,
      isDriver = j['audience'] == 'driver',
      balance = _i(j['balance']),
      monthEarned = _i(j['month_earned']),
      dayPrice = _i(j['day_price']),
      channel = '${j['channel'] ?? '@movexgo_uz'}',
      linkTg = '${j['link_tg'] ?? ''}',
      linkSms = '${j['link_sms'] ?? ''}',
      amounts = {for (final e in (j['amounts'] as Map? ?? const {}).entries) '${e.key}': _i(e.value)},
      region = j['region'] as String?,
      regions = [for (final r in (j['regions'] as List? ?? const [])) '$r'],
      minOrders = _i(j['min_orders']),
      pointsPerOrder = _i(j['points_per_order']),
      tgLinked = j['tg_linked'] == true,
      commissionFreeUntil = _d(j['commission_free_until']),
      priorityUntil = _d(j['priority_until']);

  final bool enabled, isDriver, tgLinked;
  final int balance, monthEarned, dayPrice, minOrders, pointsPerOrder;
  final String channel, linkTg, linkSms;

  /// Yoqilgan vazifalar va ular uchun beriladigan Go.
  final Map<String, int> amounts;
  final String? region;
  final List<String> regions;
  final DateTime? commissionFreeUntil, priorityUntil;
}

class GoTask {
  GoTask(Map j)
    : code = '${j['code']}',
      title = '${j['title'] ?? ''}',
      subtitle = '${j['subtitle'] ?? ''}',
      amount = _i(j['amount']),
      limitType = '${j['limit_type']}',
      limit = _i(j['limit_value']),
      state = '${j['state']}',
      rejectReason = j['reject_reason'] as String?,
      url = j['url'] as String?,
      progress = (j['progress'] as num?)?.toInt(),
      goal = (j['goal'] as num?)?.toInt();

  final String code, title, subtitle, limitType;

  /// open | pending (admin tekshirmoqda) | rejected | done
  final String state;
  final int amount, limit;
  final String? rejectReason, url;
  final int? progress, goal;
  bool get done => state == 'done';
}

class GoGift {
  GoGift(Map j)
    : id = _i(j['id']),
      title = '${j['title'] ?? ''}',
      description = '${j['description'] ?? ''}',
      imageUrl = j['image_url'] as String?,
      category = '${j['category']}',
      price = _i(j['price_go']),
      stock = (j['stock'] as num?)?.toInt(),
      auto = j['delivery'] == 'auto',
      soldOut = j['sold_out'] == true,
      limitReached = j['limit_reached'] == true;

  final int id, price;
  final String title, description, category;
  final String? imageUrl;

  /// null — cheksiz.
  final int? stock;
  final bool auto, soldOut, limitReached;
}

class GoRedemption {
  GoRedemption(Map j)
    : id = _i(j['id']),
      title = '${j['title'] ?? ''}',
      price = _i(j['price_go']),
      status = '${j['status']}',
      note = j['note'] as String?,
      rejectReason = j['reject_reason'] as String?,
      imageUrl = j['image_url'] as String?,
      balance = (j['balance'] as num?)?.toInt(),
      createdAt = _d(j['created_at']);

  final int id, price;
  final String title;

  /// new | done | rejected
  final String status;
  final String? note, rejectReason, imageUrl;
  final int? balance;
  final DateTime? createdAt;
}

class GoEntry {
  GoEntry(Map j)
    : id = _i(j['id']),
      amount = _i(j['amount']),
      reason = '${j['reason']}',
      title = '${j['title'] ?? ''}',
      who = j['who'] as String?,
      createdAt = _d(j['created_at']);

  final int id, amount;
  final String reason, title;
  final String? who;
  final DateTime? createdAt;
}

class GoLeader {
  GoLeader(Map j)
    : place = _i(j['place']),
      name = '${j['name'] ?? ''}',
      score = _i(j['score']),
      me = j['me'] == true,
      prize = j['prize'] as String?;

  final int place, score;
  final String name;
  final bool me;
  final String? prize;
}

class GoBoard {
  GoBoard(Map j)
    : top = [for (final r in (j['top'] as List? ?? const [])) GoLeader(r as Map)],
      regions = [for (final r in (j['regions'] as List? ?? const [])) GoLeader(r as Map)],
      myPlace = ((j['me'] as Map?)?['place'] as num?)?.toInt(),
      myScore = _i((j['me'] as Map?)?['score']),
      toTop10 = _i((j['me'] as Map?)?['to_top10']),
      hasMe = j['me'] is Map;

  final List<GoLeader> top, regions;
  final int? myPlace;
  final int myScore, toTop10;
  final bool hasMe;
}

class GoApi {
  GoApi() : _dio = testDio ?? DioClient.create();
  final Dio _dio;

  @visibleForTesting
  static Dio? testDio;

  Future<GoSummary> summary() async => GoSummary((await _dio.get('/go/balance')).data as Map);

  Future<List<GoTask>> tasks() async => [for (final t in (await _dio.get('/go/tasks')).data as List) GoTask(t as Map)];

  Future<GoTask> complete(String code, {XFile? photo}) async {
    final form = photo == null
        ? null
        : FormData.fromMap({
            'photo': MultipartFile.fromBytes(
              await photo.readAsBytes(),
              filename: photo.name.contains('.') ? photo.name : '${photo.name}.jpg',
            ),
          });
    return GoTask((await _dio.post('/go/tasks/$code/complete', data: form)).data as Map);
  }

  Future<List<GoEntry>> history({int? before}) async => [
    for (final t in (await _dio.get('/go/history', queryParameters: {'before': ?before})).data as List)
      GoEntry(t as Map),
  ];

  Future<List<GoGift>> gifts() async => [for (final g in (await _dio.get('/gifts')).data as List) GoGift(g as Map)];

  Future<List<GoRedemption>> myGifts() async => [
    for (final g in (await _dio.get('/gifts/my')).data as List) GoRedemption(g as Map),
  ];

  /// [key] bitta oyna uchun bitta: tugma ikki marta bosilsa ham, tarmoq
  /// uzilib qayta yuborilsa ham Go bir marta yechiladi.
  Future<GoRedemption> redeem(int giftId, String key) async =>
      GoRedemption((await _dio.post('/gifts/$giftId/redeem', data: {'request_key': key})).data as Map);

  static String newKey() {
    final r = Random.secure();
    return List.generate(20, (_) => r.nextInt(16).toRadixString(16)).join();
  }

  Future<GoBoard> leaderboard({bool last = false, String? region}) async => GoBoard(
    (await _dio.get('/go/leaderboard', queryParameters: {'month': last ? 'last' : 'current', 'region': ?region})).data
        as Map,
  );

  Future<void> setRegion(String region) => _dio.post('/go/region', data: {'region': region});

  /// null — Telegram allaqachon ulangan.
  Future<String?> telegramLink() async => ((await _dio.post('/go/telegram-link')).data as Map)['url'] as String?;
}

/// SMS uchun raqam: telefon kitobidan BITTA kontakt (tizim oynasi, ruxsatsiz)
/// va shu telefondan yaqinda taklif qilinganlar. Kontaktlar serverga ketmaydi.
class GoContacts {
  GoContacts._();
  static const _ch = MethodChannel('movex/contacts');
  static const _key = 'go_sms_invited';

  static bool get canPick => !kIsWeb && Platform.isAndroid;

  static Future<String?> pick() async {
    try {
      return await _ch.invokeMethod<String>('pick');
    } catch (_) {
      return null;
    }
  }

  static Future<List<String>> recent() async => (await SharedPreferences.getInstance()).getStringList(_key) ?? const [];

  static Future<void> remember(String digits) async {
    final prefs = await SharedPreferences.getInstance();
    final l = [digits, ...?prefs.getStringList(_key)?.where((x) => x != digits)];
    await prefs.setStringList(_key, l.take(20).toList());
  }
}

/// Telefondagi SMS ilovasi uchun havola. Uri.queryParameters bo'shliqni «+»
/// qiladi va SMS matnida shunday qoladi — shuning uchun qo'lda.
Uri goSmsUri(String digits9, String text, {bool ios = false}) =>
    Uri.parse('sms:+998$digits9${ios ? '&' : '?'}body=${Uri.encodeComponent(text)}');
