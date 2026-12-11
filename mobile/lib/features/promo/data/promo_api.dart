import 'package:dio/dio.dart';

import '../../../core/network/dio_client.dart';

/// Sovrinli o'yin: `/promo/*` (backend promo_service.py).
class PromoPrize {
  PromoPrize(Map j)
      : title = '${j['title'] ?? ''}',
        imageUrl = j['image_url'] as String?,
        quantity = (j['quantity'] as num?)?.toInt() ?? 1;
  final String title;
  final String? imageUrl;
  final int quantity;
}

class PromoCampaign {
  PromoCampaign(Map j)
      : title = '${j['title'] ?? ''}',
        description = j['description'] as String?,
        startsAt = DateTime.parse('${j['starts_at']}').toLocal(),
        endsAt = DateTime.parse('${j['ends_at']}').toLocal(),
        condition = '${j['condition'] ?? ''}',
        ticketsPerReferral = (j['tickets_per_referral'] as num?)?.toInt() ?? 1,
        prizes = [for (final p in (j['prizes'] as List? ?? const [])) PromoPrize(p as Map)];
  final String title;
  final String? description;
  final DateTime startsAt;
  final DateTime endsAt;
  final String condition;
  final int ticketsPerReferral;
  final List<PromoPrize> prizes;

  bool get started => DateTime.now().isAfter(startsAt);
}

class PromoMe {
  PromoMe(Map j)
      : audience = '${j['audience'] ?? 'client'}',
        code = '${j['code'] ?? ''}',
        link = '${j['link'] ?? ''}',
        invited = (j['invited'] as num?)?.toInt() ?? 0,
        confirmed = (j['confirmed'] as num?)?.toInt() ?? 0,
        tickets = [for (final t in (j['tickets'] as List? ?? const [])) '$t'],
        ticketsWaiting = (j['tickets_waiting'] as num?)?.toInt() ?? 0,
        smsLeft = (j['sms_left_today'] as num?)?.toInt() ?? 0,
        campaign = j['campaign'] is Map ? PromoCampaign(j['campaign'] as Map) : null;
  final String audience;
  final String code;
  final String link;
  final int invited;
  final int confirmed;
  final List<String> tickets;
  final int ticketsWaiting;
  final int smsLeft;
  final PromoCampaign? campaign;

  bool get isDriver => audience == 'driver';
}

class PromoWinner {
  PromoWinner(Map j)
      : place = (j['place'] as num?)?.toInt() ?? 0,
        name = '${j['name'] ?? ''}',
        phone = '${j['phone'] ?? ''}',
        prize = '${j['prize'] ?? ''}',
        ticket = '${j['ticket'] ?? ''}';
  final int place;
  final String name;
  final String phone;
  final String prize;
  final String ticket;
}

class PromoDraw {
  PromoDraw(Map j)
      : campaign = '${j['campaign'] ?? ''}',
        drawnAt = DateTime.parse('${j['drawn_at']}').toLocal(),
        participants = (j['participants'] as num?)?.toInt() ?? 0,
        winners = [for (final w in (j['winners'] as List? ?? const [])) PromoWinner(w as Map)];
  final String campaign;
  final DateTime drawnAt;
  final int participants;
  final List<PromoWinner> winners;
}

class PromoApi {
  final Dio _dio = DioClient.create();

  Future<PromoMe> me() async => PromoMe((await _dio.get('/promo/me')).data as Map);

  Future<List<PromoDraw>> winners() async =>
      [for (final d in (await _dio.get('/promo/winners')).data as List) PromoDraw(d as Map)];

  /// Возвращает, сколько SMS осталось на сегодня.
  Future<int> inviteSms(String phone) async {
    final r = await _dio.post('/promo/invite-sms', data: {'phone': phone});
    return ((r.data as Map)['sms_left_today'] as num?)?.toInt() ?? 0;
  }

  /// Ro'yxatdan o'tish ekrani: kod bormi (kirishsiz).
  Future<bool> codeValid(String code) async {
    final r = await _dio.get('/promo/check-code/${Uri.encodeComponent(code)}');
    return (r.data as Map)['valid'] == true;
  }
}
