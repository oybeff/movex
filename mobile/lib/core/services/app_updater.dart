import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:in_app_update/in_app_update.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Обновление в одно нажатие, без похода в Google Play (Шерзодбек
/// 28.12.2026): Play сам показывает окно «Доступно обновление», качает и
/// перезапускает приложение.
///
/// Работает, только если приложение стоит ИЗ Google Play. Стоит APK-файл с
/// нашей подписью — Play отвечает ошибкой, и мы молча идём дальше: версия
/// из Play подписана другим ключом и поверх такого APK не ставится никогда.
class AppUpdater {
  AppUpdater._();

  static const _askedKey = 'update_offered_at';
  static const _incoming = MethodChannel('movex/incoming');

  static Future<AppUpdateInfo?> check() async {
    if (kIsWeb || !Platform.isAndroid) return null;
    try {
      return await InAppUpdate.checkForUpdate().timeout(const Duration(seconds: 4));
    } catch (e) {
      debugPrint('Update check: $e');
      return null;
    }
  }

  static bool _ready(AppUpdateInfo? i) =>
      i != null &&
      (i.updateAvailability == UpdateAvailability.developerTriggeredUpdateInProgress ||
          (i.updateAvailability == UpdateAvailability.updateAvailable && i.immediateUpdateAllowed));

  /// Не чаще раза в сутки: отказался — сегодня больше не спрашиваем.
  static bool due(int? lastMs, DateTime now) =>
      lastMs == null || now.millisecondsSinceEpoch - lastMs >= const Duration(hours: 24).inMilliseconds;

  /// Заставка: предложить обновление. Возвращается, когда человек отказался
  /// или обновлять нечего; при согласии Play перезапустит приложение сам.
  static Future<void> offer(Future<AppUpdateInfo?> checking) async {
    final info = await checking;
    if (!_ready(info)) return;
    try {
      // Приложение поднял входящий заказ: 30 секунд на ответ, не мешаем.
      if (await _incoming.invokeMethod<bool>('openedByIncoming') == true) return;
      final prefs = await SharedPreferences.getInstance();
      final now = DateTime.now();
      if (!due(prefs.getInt(_askedKey), now)) return;
      await prefs.setInt(_askedKey, now.millisecondsSinceEpoch);
      await InAppUpdate.performImmediateUpdate();
    } catch (e) {
      debugPrint('Update: $e');
    }
  }

  /// Кнопка «Обновить» на экране обязательного обновления. false — Play
  /// обновить на месте не может, открываем магазин.
  static Future<bool> now() async {
    final info = await check();
    if (!_ready(info)) return false;
    try {
      // Отказ — тоже ответ: магазин поверх него открывать не нужно.
      return await InAppUpdate.performImmediateUpdate() != AppUpdateResult.inAppUpdateFailed;
    } catch (e) {
      debugPrint('Update: $e');
      return false;
    }
  }
}
