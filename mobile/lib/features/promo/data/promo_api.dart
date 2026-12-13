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
        mode = '${j['mode'] ?? 'draw'}',
        prizes = [for (final p in (j['prizes'] as List? ?? const [])) PromoPrize(p as Map)];
  final String title;
  final String? description;
  final DateTime startsAt;
  final DateTime endsAt;
  final String condition;
  final int ticketsPerReferral;

  /// draw — RANDOM qur'a; leaderboard — eng ko'p ball yutadi (12.12.2026).
  final String mode;
  final List<PromoPrize> prizes;

  bool get isLeaderboard => mode == 'leaderboard';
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
        campaign = j['campaign'] is Map ? PromoCampaign(j['campaign'] as Map) : null,
        points = (j['points'] as num?)?.toInt() ?? 0,
        rank = (j['rank'] as num?)?.toInt(),
        leaders = [for (final l in (j['leaders'] as List? ?? const [])) PromoLeader(l as Map)];
  final String audience;
  final String code;
  final String link;
  final int invited;
  final int confirmed;
  final List<String> tickets;
  final int ticketsWaiting;
  final int smsLeft;
  final PromoCampaign? campaign;

  /// Faqat leaderboard rejimida: ball (= shu aksiyadagi chiptalar), o'rin, top-5.
  final int points;
  final int? rank;
  final List<PromoLeader> leaders;

  bool get isDriver => audience == 'driver';
  bool get isLeaderboard => campaign?.isLeaderboard ?? false;
}

class PromoLeader {
  PromoLeader(Map j)
      : place = (j['place'] as num?)?.toInt() ?? 0,
        name = '${j['name'] ?? ''}',
        points = (j['points'] as num?)?.toInt() ?? 0,
        me = j['me'] == true;
  final int place;
  final String name;
  final int points;
  final bool me;
}

class PromoWinner {
  PromoWinner(Map j)
      : place = (j['place'] as num?)?.toInt() ?? 0,
        name = '${j['name'] ?? ''}',
        phone = '${j['phone'] ?? ''}',
        prize = '${j['prize'] ?? ''}',
        ticket = '${j['ticket'] ?? ''}',
        points = (j['points'] as num?)?.toInt();
  final int place;
  final String name;
  final String phone;
  final String prize;
  final String ticket;
  final int? points;
}

class PromoDraw {
  PromoDraw(Map j)
      : campaign = '${j['campaign'] ?? ''}',
        drawnAt = DateTime.parse('${j['drawn_at']}').toLocal(),
        participants = (j['participants'] as num?)?.toInt() ?? 0,
        isLeaderboard = j['mode'] == 'leaderboard',
        winners = [for (final w in (j['winners'] as List? ?? const [])) PromoWinner(w as Map)];
  final String campaign;
  final DateTime drawnAt;
  final int participants;
  final bool isLeaderboard;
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
