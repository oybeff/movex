import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:movex_go/core/network/dio_client.dart';

/// Обрыв связи: чтение повторяется один раз, запись — никогда.
class _Flaky implements HttpClientAdapter {
  _Flaky(this.failures);
  int failures;
  int calls = 0;

  @override
  Future<ResponseBody> fetch(RequestOptions o, Stream<Uint8List>? s, Future<void>? c) async {
    calls++;
    if (failures-- > 0) throw const SocketException('dropped');
    return ResponseBody.fromString('[]', 200, headers: {
      'content-type': ['application/json'],
    });
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  (Dio, _Flaky) make(int failures) {
    final a = _Flaky(failures);
    final dio = Dio(BaseOptions(baseUrl: 'http://x'))..httpClientAdapter = a;
    dio.interceptors.add(RetryGet(dio, delay: Duration.zero));
    return (dio, a);
  }

  test('GET: оборвалось один раз — второй ответ доходит', () async {
    final (dio, a) = make(1);
    expect((await dio.get('/t')).statusCode, 200);
    expect(a.calls, 2);
  });
  test('GET: сети нет — ошибка после одного повтора', () async {
    final (dio, a) = make(9);
    await expectLater(dio.get('/t'), throwsA(isA<DioException>()));
    expect(a.calls, 2);
  });
  test('POST не повторяется', () async {
    final (dio, a) = make(1);
    await expectLater(dio.post('/orders'), throwsA(isA<DioException>()));
    expect(a.calls, 1);
  });
}
