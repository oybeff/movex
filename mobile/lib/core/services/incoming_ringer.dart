import 'dart:async';
import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../app_flavor.dart';

/// «Звонок» входящего заказа водителю (Шерзодбек 05.12.2026, «как Yandex
/// Taxi / Uzum Tezkor»): своя мелодия по кругу, пока заказ не взят, не
/// отклонён и не истекли 30 с. Сам звонок — нативный (IncomingRing.kt),
/// чтобы он работал и при закрытом приложении, когда его поднимает push.
/// Здесь — только вход в него для открытых экранов.
///
/// Только MoveX GO Driver под Android; в остальных местах — тишина.
class IncomingRinger {
  IncomingRinger._();

  static const _ch = MethodChannel('movex/incoming');

  static bool get _supported => !kIsWeb && Platform.isAndroid && AppFlavor.isDriver;

  /// Экран входящего заказа открылся. Если push уже звонит — мелодия не
  /// начинается заново.
  static Future<void> start(String title, String body) async {
    if (!_supported) return;
    try {
      await _ch.invokeMethod('ring', {'title': title, 'body': body});
    } catch (e) {
      debugPrint('IncomingRinger.start: $e');
    }
  }

  /// Заказ взят, отклонён или истёк — тишина.
  static Future<void> stop() async {
    if (!_supported) return;
    try {
      await _ch.invokeMethod('stop');
    } catch (e) {
      debugPrint('IncomingRinger.stop: $e');
    }
  }

  /// Разрешено ли «Поверх других приложений». Не Android-водитель — true:
  /// спрашивать нечего.
  static Future<bool> canOverlay() async {
    if (!_supported) return true;
    try {
      return await _ch.invokeMethod<bool>('canOverlay') ?? true;
    } catch (_) {
      return true;
    }
  }

  static Future<void> openOverlaySettings() async {
    if (!_supported) return;
    try {
      await _ch.invokeMethod('openOverlaySettings');
    } catch (_) {}
  }
}

/// Пока висит экран входящего заказа — раз в 3 с спрашивает сервер, свободен
/// ли он ещё. Заказ «кто первый взял»: взял другой водитель — у остальных
/// звонок сразу умолкает, а не играет до конца 30 с (Шерзодбек 11.12.2026).
/// Сеть упала — молчим и ждём следующего раза.
Timer watchIncomingTaken({
  required Future<bool> Function() stillOpen,
  required void Function() onTaken,
}) {
  var busy = false;
  return Timer.periodic(const Duration(seconds: 3), (t) async {
    if (busy || !t.isActive) return;
    busy = true;
    try {
      if (!await stillOpen() && t.isActive) {
        t.cancel();
        onTaken();
      }
    } catch (_) {
    } finally {
      busy = false;
    }
  });
}
