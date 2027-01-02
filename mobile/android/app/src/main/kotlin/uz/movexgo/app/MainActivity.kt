package uz.movexgo.app

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.ContactsContract
import android.provider.Settings
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import com.android.installreferrer.api.InstallReferrerClient
import com.android.installreferrer.api.InstallReferrerStateListener
import com.yandex.mapkit.MapKitFactory

// FlutterFragmentActivity, oddiy FlutterActivity emas: local_auth
// (barmoq izi / yuz) tizim oynasini FragmentActivity ustida ochadi va
// aks holda ishga tushganda yiqiladi.
class MainActivity: FlutterFragmentActivity() {
    override fun onCreate(savedInstanceState: android.os.Bundle?) {
        // Ключ и язык задаются ОДИН раз за жизнь процесса. Activity
        // пересоздаётся при живом процессе (вышел кнопкой «Назад» и снова
        // открыл), а MapKit к этому моменту уже инициализирован — повторный
        // setApiKey() падает с AssertionError, приложение закрывалось.
        if (!mapKitConfigured) {
            // Важно: сначала ключ
            MapKitFactory.setApiKey("d4a9d1e8-3f25-47a4-8ae1-ebbf04682c3d")
            // Язык карты, адресов и поиска. Без него MapKit берёт язык
            // системы, и на телефоне с английским интерфейсом адреса
            // приходили как «Uzbekistan, Tashkent, Writers' Alley». Язык
            // меняется только до инициализации — новый вступит после
            // перезапуска приложения.
            MapKitFactory.setLocale(mapLocale())
            mapKitConfigured = true
        }
        super.onCreate(savedInstanceState)
        showOverLockIfIncoming(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        showOverLockIfIncoming(intent)
    }

    /**
     * Открыли входящим заказом (push или нажатие на звонок) — экран
     * включается и показывается поверх блокировки, как звонок. Снимается,
     * когда Flutter закрыл экран заказа (`stop`).
     */
    private fun showOverLockIfIncoming(i: Intent?) {
        if (i?.getBooleanExtra(IncomingRing.EXTRA_INCOMING, false) != true) return
        setOverLock(true)
    }

    private fun setOverLock(on: Boolean) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(on)
            setTurnScreenOn(on)
        }
    }

    /**
     * Канал «movex/incoming» — звонок входящего заказа и разрешение
     * «Поверх других приложений» (incoming_ringer.dart).
     */
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // Sovrinli o'yin: Google Play referrer («ref=KOD») — ro'yxatdan
        // o'tishda taklif kodi o'zi to'ladi (referral_code.dart).
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "movex/referrer")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "get" -> readInstallReferrer { result.success(it) }
                    // Аналитика рекламы: откуда и когда установили (install_report.dart)
                    "install" -> readInstallReferrer { ref ->
                        result.success(
                            mapOf(
                                "referrer" to ref,
                                "installer" to installerPackage(),
                                "installed_at" to packageManager.getPackageInfo(packageName, 0).firstInstallTime,
                            )
                        )
                    }
                    // Go bonus: «bitta telefon — bitta hisob» (install_report.dart)
                    "device" -> result.success(
                        Settings.Secure.getString(contentResolver, Settings.Secure.ANDROID_ID))
                    else -> result.notImplemented()
                }
            }
        // Go bonus: SMS taklif uchun BITTA raqam — tizim oynasidan, kontaktlarga
        // ruxsatsiz (READ_CONTACTS yo'q, ro'yxatni ilova ko'rmaydi).
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "movex/contacts")
            .setMethodCallHandler { call, result ->
                if (call.method != "pick") {
                    result.notImplemented()
                } else {
                    contactResult?.success(null)
                    contactResult = result
                    try {
                        @Suppress("DEPRECATION")
                        startActivityForResult(
                            Intent(Intent.ACTION_PICK, ContactsContract.CommonDataKinds.Phone.CONTENT_URI),
                            PICK_CONTACT)
                    } catch (e: Exception) {
                        contactResult = null
                        result.success(null)
                    }
                }
            }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "movex/incoming")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "ring" -> {
                        IncomingRing.ring(
                            this,
                            call.argument<String>("title") ?: "",
                            call.argument<String>("body") ?: "",
                            bringToFront = false,
                        )
                        result.success(null)
                    }
                    "stop" -> {
                        IncomingRing.stop(this)
                        setOverLock(false)
                        result.success(null)
                    }
                    "openedByIncoming" ->
                        result.success(intent?.getBooleanExtra(IncomingRing.EXTRA_INCOMING, false) == true)
                    "canOverlay" -> result.success(IncomingRing.canOverlay(this))
                    "openOverlaySettings" -> {
                        try {
                            startActivity(
                                Intent(
                                    Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                    Uri.parse("package:$packageName"),
                                ),
                            )
                            result.success(true)
                        } catch (e: Exception) {
                            result.success(false)
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private var contactResult: MethodChannel.Result? = null

    @Deprecated("startActivityForResult")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode != PICK_CONTACT) {
            @Suppress("DEPRECATION")
            super.onActivityResult(requestCode, resultCode, data)
            return
        }
        val uri = if (resultCode == RESULT_OK) data?.data else null
        val number = try {
            uri?.let {
                contentResolver.query(
                    it, arrayOf(ContactsContract.CommonDataKinds.Phone.NUMBER), null, null, null,
                )?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
            }
        } catch (e: Exception) {
            null
        }
        contactResult?.success(number)
        contactResult = null
    }

    /** Play Install Referrer; har qanday xato — null (kod qo'lda kiritiladi). */
    private fun readInstallReferrer(done: (String?) -> Unit) {
        var answered = false
        fun answer(v: String?) {
            if (!answered) {
                answered = true
                runOnUiThread { done(v) }
            }
        }
        try {
            val client = InstallReferrerClient.newBuilder(this).build()
            client.startConnection(object : InstallReferrerStateListener {
                override fun onInstallReferrerSetupFinished(code: Int) {
                    val ref = try {
                        if (code == InstallReferrerClient.InstallReferrerResponse.OK)
                            client.installReferrer.installReferrer else null
                    } catch (e: Exception) {
                        null
                    }
                    try { client.endConnection() } catch (_: Exception) {}
                    answer(ref)
                }

                override fun onInstallReferrerServiceDisconnected() = answer(null)
            })
        } catch (e: Exception) {
            answer(null)
        }
    }

    /** Кто установил: com.android.vending — Google Play, иначе APK-файл. */
    private fun installerPackage(): String? = try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R)
            packageManager.getInstallSourceInfo(packageName).installingPackageName
        else
            @Suppress("DEPRECATION") packageManager.getInstallerPackageName(packageName)
    } catch (e: Exception) {
        null
    }

    companion object {
        private var mapKitConfigured = false
        private const val PICK_CONTACT = 4107
    }

    /** Язык приложения: shared_preferences пишет ключ с префиксом «flutter.». */
    private fun mapLocale(): String {
        val prefs = getSharedPreferences("FlutterSharedPreferences", MODE_PRIVATE)
        return when (prefs.getString("flutter.selected_language", "uz")) {
            "ru" -> "ru_RU"
            else -> "uz_UZ"
        }
    }
}
