package uz.movexgo.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * Push входящего заказа (`ring=1`, см. push_service.py) — звонок и
 * приложение поверх других. Объявлен ТОЛЬКО в манифесте flavor'а driver.
 *
 * Отдельный ресивер на тот же broadcast, что и у firebase_messaging: плагин
 * свой не отдаёт (его FlutterFirebaseMessagingReceiver передаёт сообщение
 * в Dart), а сервис FCM у плагина пустой. Broadcast получают оба — Dart
 * продолжает видеть сообщение как раньше.
 *
 * Работает и при закрытом приложении: для broadcast Android поднимает
 * процесс сам, Flutter-движок не нужен.
 */
class IncomingRingReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val extras = intent.extras ?: return
        // Заказ уже взял другой водитель — звонок по нему умолкает
        if (extras.getString("ring_cancel") == "1") {
            IncomingRing.cancelIfRef(context, extras.getString("ref"))
            return
        }
        if (extras.getString("ring") != "1") return
        // Водитель ушёл с линии — заказ не нужен, не звоним
        if (!IncomingRing.driverOnline(context)) return
        IncomingRing.ring(
            context,
            extras.getString("title") ?: "",
            extras.getString("body") ?: "",
            bringToFront = true,
            ref = extras.getString("ref"),
        )
    }
}
