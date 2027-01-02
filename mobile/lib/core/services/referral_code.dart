import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Sovrinli o'yin: taklif kodi, kelgan havoladan.
///
/// Havola movexgo.uz/r/KOD Android'da Google Play'ga
/// `&referrer=ref%3DKOD` bilan olib boradi. Play shu satrni o'rnatishdan
/// keyin ilovaga beradi (Install Referrer, MainActivity «movex/referrer»).
/// Bir marta o'qiladi va saqlanadi: ro'yxatdan o'tish ekranida kod o'zi
/// to'ladi. iPhone va o'zi yuklab olganlar kodni qo'lda kiritadi.
class ReferralCode {
  ReferralCode._();

  static const _ch = MethodChannel('movex/referrer');
  static const _key = 'referral_code_from_link';
  static const _readKey = 'referral_code_read';
  static const _channelKey = 'referral_channel';

  static Future<String?> fromLink() async {
    final prefs = await SharedPreferences.getInstance();
    if (prefs.getBool(_readKey) == true) return prefs.getString(_key);
    String? code;
    if (!kIsWeb && Platform.isAndroid) {
      try {
        final raw = await _ch.invokeMethod<String>('get').timeout(const Duration(seconds: 4));
        code = parse(raw);
        final c = parseChannel(raw);
        if (c != null) await prefs.setString(_channelKey, c);
      } catch (_) {}
    }
    await prefs.setBool(_readKey, true);
    if (code != null) await prefs.setString(_key, code);
    return code;
  }

  /// Taklif qayerdan keldi: sms yoki tg (Go bonusda har xil ball).
  static Future<String?> channel() async => (await SharedPreferences.getInstance()).getString(_channelKey);

  static String? parseChannel(String? referrer) {
    final c = Uri.splitQueryString(referrer ?? '')['ch'];
    return c == 'sms' || c == 'tg' ? c : null;
  }

  /// «ref=ABC2345&utm_source=…» → ABC2345. Organik o'rnatish — null.
  static String? parse(String? referrer) {
    if (referrer == null || referrer.isEmpty) return null;
    final params = Uri.splitQueryString(referrer);
    final c = (params['ref'] ?? '').toUpperCase().replaceAll(RegExp(r'[^A-Z0-9]'), '');
    return c.length >= 4 && c.length <= 12 ? c : null;
  }
}
