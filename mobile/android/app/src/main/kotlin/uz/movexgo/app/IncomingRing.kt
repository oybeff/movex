package uz.movexgo.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.media.AudioAttributes
import android.net.Uri
import android.provider.Settings
import android.util.Log

/**
 * «Звонок» входящего заказа водителю (Шерзодбек 05.12.2026: «как Yandex
 * Taxi / Uzum Tezkor — не один раз пикнуть, а играть, пока не взял, и
 * всплывать поверх других приложений»).
 *
 * Звонок — это уведомление с FLAG_INSISTENT: Android сам крутит мелодию
 * канала по кругу, пока уведомление висит, и снимает его через 30 с
 * (setTimeoutAfter) — столько живёт предложение на экране водителя
 * (Шерзодбек 11.12.2026: «кто первый взял, тому и ушёл, один водитель —
 * играет у него 30 сек»). Взял другой — сервер шлёт `ring_cancel` с тем же
 * `ref`, и звонок умолкает сразу.
 * Так звонок работает и при закрытом приложении: процесс поднимает
 * IncomingRingReceiver на push, Flutter для этого не нужен.
 *
 * Поверх других приложений — обычный запуск MainActivity из фона. Android
 * это разрешает, только если водитель включил «Поверх других приложений»
 * (SYSTEM_ALERT_WINDOW, объявлен в манифесте flavor'а driver). Не включил —
 * остаётся звонок и уведомление, нажатие открывает приложение.
 */
object IncomingRing {
    private const val TAG = "IncomingRing"

    /** Звук канала после создания поменять нельзя — новый звук = новый id. */
    const val CHANNEL = "movex_incoming_v1"
    const val NOTIF_ID = 7001
    const val TIMEOUT_MS = 30_000L
    const val EXTRA_INCOMING = "movex_incoming"

    private fun nm(ctx: Context) =
        ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    private fun ensureChannel(ctx: Context) {
        val nm = nm(ctx)
        if (nm.getNotificationChannel(CHANNEL) != null) return
        val ch = NotificationChannel(CHANNEL, "Yangi buyurtma", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "Kiruvchi buyurtma — qabul qilguningizcha jiringlaydi"
            setSound(
                Uri.parse("android.resource://${ctx.packageName}/${R.raw.movex_order}"),
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build(),
            )
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 600, 400, 600, 400, 600)
            enableLights(true)
            lightColor = Color.rgb(0x31, 0x6D, 0xC8)
            lockscreenVisibility = Notification.VISIBILITY_PUBLIC
        }
        nm.createNotificationChannel(ch)
    }

    fun isRinging(ctx: Context): Boolean =
        try {
            nm(ctx).activeNotifications.any { it.id == NOTIF_ID }
        } catch (e: Exception) {
            false
        }

    fun canOverlay(ctx: Context): Boolean = Settings.canDrawOverlays(ctx)

    private fun openIntent(ctx: Context) =
        Intent(ctx, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            .putExtra(EXTRA_INCOMING, true)

    /**
     * Звонит, если ещё не звонит: push и экран заказа зовут это оба, и
     * повторный notify начал бы мелодию сначала.
     */
    /** Какой заказ сейчас звонит (`quick:12`), чтобы отбой чужого не глушил. */
    private fun prefs(ctx: Context) = ctx.getSharedPreferences("movex_ring", Context.MODE_PRIVATE)

    fun ring(ctx: Context, title: String, body: String, bringToFront: Boolean, ref: String? = null) {
        try {
            if (!isRinging(ctx)) {
                prefs(ctx).edit().putString("ref", ref).apply()
                ensureChannel(ctx)
                val tap = PendingIntent.getActivity(
                    ctx, NOTIF_ID, openIntent(ctx),
                    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
                )
                val n = Notification.Builder(ctx, CHANNEL)
                    .setSmallIcon(R.drawable.ic_notification)
                    .setColor(Color.rgb(0x31, 0x6D, 0xC8))
                    .setContentTitle(title)
                    .setContentText(body)
                    .setCategory(Notification.CATEGORY_CALL)
                    .setVisibility(Notification.VISIBILITY_PUBLIC)
                    .setContentIntent(tap)
                    .setAutoCancel(true)
                    .setTimeoutAfter(TIMEOUT_MS)
                    .build()
                n.flags = n.flags or Notification.FLAG_INSISTENT
                nm(ctx).notify(NOTIF_ID, n)
            }
        } catch (e: Exception) {
            Log.w(TAG, "ring: $e")
        }
        if (bringToFront && canOverlay(ctx)) {
            try {
                ctx.startActivity(openIntent(ctx))
            } catch (e: Exception) {
                Log.w(TAG, "bringToFront: $e")
            }
        }
    }

    /**
     * Заказ взял другой водитель. Глушим, только если звонит ИМЕННО он:
     * отбой мог прийти по заказу, который у этого водителя уже не звонит,
     * а звонит другой, новый.
     */
    fun cancelIfRef(ctx: Context, ref: String?) {
        if (ref.isNullOrEmpty() || !isRinging(ctx)) return
        if (prefs(ctx).getString("ref", null) == ref) stop(ctx)
    }

    fun stop(ctx: Context) {
        try {
            nm(ctx).cancel(NOTIF_ID)
        } catch (e: Exception) {
            Log.w(TAG, "stop: $e")
        }
    }

    /** Водитель на линии? Тот же ключ, что пишет driver_orders_tab.dart. */
    fun driverOnline(ctx: Context): Boolean =
        ctx.getSharedPreferences("FlutterSharedPreferences", Context.MODE_PRIVATE)
            .getBoolean("flutter.driver_online", false)
}
