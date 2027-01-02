import 'dart:convert';
import 'dart:io' show Platform;
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../network/dio_client.dart';

/// Аналитика рекламы: один раз сообщает серверу «приложение установлено»
/// и откуда человек пришёл (referrer из Google Play), `POST /stat/install`.
/// Дальше номер установки уходит в заголовке `X-Install-Id`, и сервер
/// связывает установку с аккаунтом. Номер случайный, к телефону и
/// рекламному ID отношения не имеет.
///
/// Нет сети — попробуем при следующем запуске. Ошибки глотаются.
class InstallReport {
  InstallReport._();

  static const _ch = MethodChannel('movex/referrer');
  static const _idKey = 'install_id';

  /// Время установки, о которой уже сообщили. Не просто флаг: Android
  /// восстанавливает настройки из резервной копии на новом телефоне, и
  /// новая установка осталась бы незамеченной.
  static const _sentKey = 'install_reported_at';

  static Future<String> id() async {
    final prefs = await SharedPreferences.getInstance();
    final old = prefs.getString(_idKey);
    if (old != null) return old;
    return _newId(prefs);
  }

  static Future<String> _newId(SharedPreferences prefs) async {
    final r = Random.secure();
    final v = 'a${List.generate(16, (_) => r.nextInt(256).toRadixString(16).padLeft(2, '0')).join()}';
    await prefs.setString(_idKey, v);
    return v;
  }

  static String? _device;

  /// «Bitta telefon — bitta hisob» (Go bonus): ilova qayta o'rnatilsa ham
  /// o'zgarmaydigan belgi. Xom raqam emas, uning xeshi ketadi.
  static Future<String?> device() async {
    if (_device != null || kIsWeb || !Platform.isAndroid) return _device;
    try {
      final raw = await _ch.invokeMethod<String>('device').timeout(const Duration(seconds: 3));
      if (raw != null && raw.isNotEmpty) _device = sha256.convert(utf8.encode('movexgo:$raw')).toString();
    } catch (_) {}
    return _device;
  }

  static Future<void> send() async {
    if (kIsWeb || !Platform.isAndroid) return;
    try {
      final info = await _ch.invokeMapMethod<String, dynamic>('install').timeout(const Duration(seconds: 6));
      if (info == null) return;
      await report(info);
    } catch (e) {
      debugPrint('Install report: $e');
    }
  }

  @visibleForTesting
  static Future<bool> report(Map<String, dynamic> info, {Dio? dio}) async {
    final prefs = await SharedPreferences.getInstance();
    final at = (info['installed_at'] as num?)?.toInt() ?? 0;
    final sent = prefs.getInt(_sentKey);
    if (sent == at) return false;
    final installId = sent == null ? await id() : await _newId(prefs);
    await (dio ?? DioClient.create()).post('/stat/install', data: {
      'install_id': installId,
      'referrer': info['referrer'],
      'installer': info['installer'],
      'installed_at': at,
    });
    await prefs.setInt(_sentKey, at);
    return true;
  }
}
