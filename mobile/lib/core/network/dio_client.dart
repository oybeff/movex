import '../widgets/session_expired_dialog.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../app_flavor.dart';
import '../services/install_report.dart';

import '../constants/app_config.dart';
import '../../main.dart';

bool _sessionDialogShown = false;

/// Admin P5: qaysi ilova, qaysi versiya — har so'rovda. Server shundan
/// «oxirgi faollik» (push auditoriyasi) va «eski versiyada» ni sanaydi.
Map<String, String>? _appHeaders;
Future<Map<String, String>> _appInfoHeaders() async {
  if (_appHeaders != null) return _appHeaders!;
  String version = '';
  try {
    version = (await PackageInfo.fromPlatform()).version;
  } catch (_) {}
  final platform = kIsWeb
      ? 'web'
      : defaultTargetPlatform == TargetPlatform.iOS
          ? 'ios'
          : 'android';
  return _appHeaders = {
    if (version.isNotEmpty) 'X-App-Version': version,
    'X-App-Platform': platform,
    'X-App-Flavor': AppFlavor.isDriver ? 'driver' : 'client',
  };
}

/// Один повтор чтения, если связь оборвалась: мобильная сеть часто роняет
/// первое соединение, а второе проходит сразу. Только GET — повтор POST мог
/// бы создать второй заказ или платёж.
class RetryGet extends Interceptor {
  RetryGet(this._dio, {this.delay = const Duration(milliseconds: 600)});

  final Dio _dio;
  final Duration delay;
  static const _flag = 'retried';

  @override
  Future<void> onError(DioException err, ErrorInterceptorHandler handler) async {
    final o = err.requestOptions;
    final dropped = err.type == DioExceptionType.connectionError ||
        err.type == DioExceptionType.connectionTimeout ||
        err.type == DioExceptionType.receiveTimeout ||
        // Сервер закрыл соединение на полуслове — dio зовёт это unknown
        (err.type == DioExceptionType.unknown && err.response == null);
    if (!dropped || o.method.toUpperCase() != 'GET' || o.extra[_flag] == true) {
      return handler.next(err);
    }
    o.extra[_flag] = true;
    await Future<void>.delayed(delay);
    try {
      handler.resolve(await _dio.fetch<dynamic>(o));
    } on DioException catch (e) {
      handler.next(e);
    }
  }
}

class DioClient {
  static Dio create() {
    final dio = Dio(
      BaseOptions(
        // Manzil yig'ish vaqtida beriladi (--dart-define=API_BASE_URL=...).
        // Ilgari bu yerda dasturchining uy IP si turardi.
        baseUrl: AppConfig.apiBaseUrl,
        // 30 s ulanish kutish — telefon Wi-Fi dan 4G ga o'tganda ekran yarim
        // daqiqa aylanib turardi (Sherzodbek 29.12).
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(seconds: 30),
        headers: {
          "Content-Type": "application/json",
          "accept": "application/json",
        },
      ),
    );

    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final prefs = await SharedPreferences.getInstance();
          final token = prefs.getString("token");

          if (token != null) {
            options.headers["Authorization"] = "Bearer $token";
          }
          options.headers.addAll(await _appInfoHeaders());
          if (!kIsWeb) {
            options.headers['X-Install-Id'] = await InstallReport.id();
            final device = await InstallReport.device();
            if (device != null) options.headers['X-Device-Id'] = device;
          }

          // O'qish so'rovi uzoq osilib turmasin: qayta urinish bor (RetryGet)
          if (options.method == 'GET' && options.receiveTimeout == const Duration(seconds: 30)) {
            options.receiveTimeout = const Duration(seconds: 15);
          }

          // Tokenning bir qismini ham jurnalga yozmaymiz: qurilma
          // jurnallari boshqa ilovalar va crash-hisobotlarga tushadi.
          if (kDebugMode) {
            debugPrint('→ ${options.method} ${options.path}');
          }

          return handler.next(options);
        },
        onError: (DioException e, handler) async {
          if (kDebugMode) {
            debugPrint('✕ ${e.response?.statusCode} ${e.requestOptions.path}');
          }

          // 403 с X-Account-Blocked — администратор заблокировал аккаунт.
          // Раньше приложение молча показывало «?» и прочерки.
          final blocked = e.response?.statusCode == 403 &&
              e.response?.headers.value('x-account-blocked') == '1';
          String? reason;
          if (blocked) {
            final data = e.response?.data;
            reason = data is Map ? data['detail']?.toString() : null;
          }

          // 401 — token yaroqsiz: seansni tozalab, kirish sahifasiga
          if (e.response?.statusCode == 401 || blocked) {
            final prefs = await SharedPreferences.getInstance();
            final hadSession = prefs.getString('token') != null;
            await prefs.remove('token');
            await prefs.remove('role');
            await prefs.remove('user_id');

            // U1 «Qayta kirish kerak»: человек должен понять, почему его
            // выкинуло, а не оказаться на входе молча. Окно одно, даже если
            // разом упали несколько запросов.
            final ctx = appRouter.routerDelegate.navigatorKey.currentContext;
            if (hadSession && ctx != null && ctx.mounted && !_sessionDialogShown) {
              _sessionDialogShown = true;
              // ignore: use_build_context_synchronously
              await showSessionExpiredDialog(ctx, blockedReason: blocked ? (reason ?? '') : null);
              _sessionDialogShown = false;
            }
            appRouter.go('/login');
          }

          return handler.next(e);
        },
      ),
    );

    dio.interceptors.add(RetryGet(dio));

    // To'liq jurnal — so'rov va javob tanasi bilan. Faqat qo'lda yoqilganda
    // va faqat debug yig'ilmada: reliz ilovada bu foydalanuvchi ma'lumotlarini
    // qurilma jurnaliga chiqarib yuboradi.
    if (kDebugMode && AppConfig.verboseNetworkLog) {
      dio.interceptors.add(
        LogInterceptor(
          request: true,
          requestBody: true,
          responseBody: true,
          responseHeader: false,
        ),
      );
    }

    return dio;
  }
}
