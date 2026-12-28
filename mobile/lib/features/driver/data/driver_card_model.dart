import 'package:shared_preferences/shared_preferences.dart';

import '../../taxi/data/card_api.dart';

/// Карты водителя для вывода — те же привязанные карты `/cards/`: форму и
/// SMS-код показывает Multicard, код проверяет банк.
///
/// До 1.0.29 номер вводился в приложении, «SMS-код» не отправлялся вообще,
/// и подходили любые 6 цифр. Такие карты никто не подтверждал — стираем
/// их с телефона вместе с полным номером.
Future<List<BankCard>> loadPayoutCards() async {
  final prefs = await SharedPreferences.getInstance();
  for (final k in prefs.getKeys().where((k) => k.startsWith('driver_payout_cards_')).toList()) {
    await prefs.remove(k);
  }
  // Multicard выводит только на Uzcard и Humo
  return [
    for (final c in await CardApi().list())
      if (c.ps == 'uzcard' || c.ps == 'humo') c,
  ];
}
