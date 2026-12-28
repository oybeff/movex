import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:movex_go/core/services/app_updater.dart';
import 'package:movex_go/core/services/install_report.dart';
import 'package:movex_go/core/services/push_service.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Аналитика установок, обновление в одно нажатие и нажатие на push (1.0.31).
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('установка', () {
    late List<Map> sent;
    late Dio dio;
    var fail = false;
    setUp(() {
      SharedPreferences.setMockInitialValues({});
      sent = [];
      fail = false;
      dio = Dio()
        ..interceptors.add(InterceptorsWrapper(onRequest: (o, h) {
          if (fail) return h.reject(DioException(requestOptions: o));
          sent.add(o.data as Map);
          h.resolve(Response(requestOptions: o, statusCode: 204));
        }));
    });
    const info = {'referrer': 'utm_source=ig', 'installer': 'com.android.vending', 'installed_at': 1000};

    test('сообщает один раз, с меткой рекламы', () async {
      expect(await InstallReport.report(info, dio: dio), true);
      expect(await InstallReport.report(info, dio: dio), false);
      expect(sent.length, 1);
      expect(sent[0]['referrer'], 'utm_source=ig');
      expect(sent[0]['install_id'], await InstallReport.id());
    });
    test('не дошло — повторит с тем же номером', () async {
      fail = true;
      await expectLater(InstallReport.report(info, dio: dio), throwsA(isA<DioException>()));
      final id = await InstallReport.id();
      fail = false;
      expect(await InstallReport.report(info, dio: dio), true);
      expect(sent.single['install_id'], id);
    });
    test('настройки приехали из копии на новый телефон — это новая установка', () async {
      await InstallReport.report(info, dio: dio);
      await InstallReport.report({...info, 'installed_at': 2000}, dio: dio);
      expect(sent.length, 2);
      expect(sent[0]['install_id'] == sent[1]['install_id'], false);
    });
    test('номер подходит серверу', () async {
      expect(RegExp(r'^[A-Za-z0-9_-]{8,40}$').hasMatch(await InstallReport.id()), true);
    });
  });

  test('обновление предлагается не чаще раза в сутки', () {
    final now = DateTime(2026, 12, 28, 12);
    int ago(int h) => now.subtract(Duration(hours: h)).millisecondsSinceEpoch;
    expect(AppUpdater.due(null, now), true);
    expect(AppUpdater.due(ago(23), now), false);
    expect(AppUpdater.due(ago(24), now), true);
  });

  test('нажатие на push ждёт конца заставки и не обходит ПИН', () {
    final got = <Map>[];
    final s = PushService.instance..onOpen = got.add;
    s.hold();
    s.opened({'screen': 'documents'});
    expect(got, isEmpty);
    s.release(open: true);
    expect(got.single['screen'], 'documents');
    s.hold();
    s.opened({'type': 'system'});
    s.release(open: false); // не вошёл — открывать нечего
    expect(got.length, 1);
    s.opened({'type': 'system'}); // приложение уже открыто
    expect(got.length, 2);
  });
}
