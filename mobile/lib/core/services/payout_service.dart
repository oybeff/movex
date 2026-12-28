import 'package:dio/dio.dart';

import '../models/payout_model.dart';
import '../network/dio_client.dart';

/// Pul yechish arizalari.
///
/// Eng kam summa serverda tekshiriladi (50 000 so'm) — bu yerda takrorlamaymiz,
/// aks holda ikki joyda ikki xil qoida paydo bo'lardi.
class PayoutService {
  final Dio _dio = DioClient.create();

  /// Ushlanma va eng kam summa — ariza berishdan OLDIN ko'rsatish uchun.
  Future<PayoutSettingsModel> getSettings() async {
    final response = await _dio.get('/payouts/settings');
    return PayoutSettingsModel.fromJson(response.data as Map<String, dynamic>);
  }

  Future<List<PayoutRequestModel>> getMyRequests() async {
    final response = await _dio.get('/payouts/');
    final List<dynamic> data = response.data as List<dynamic>;
    return data
        .map((e) => PayoutRequestModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// [cardId] — карта, привязанная через Multicard (водитель). [cardNumber] —
  /// старый экран владельца в клиентском приложении. Нужно ровно одно.
  Future<PayoutRequestModel> createRequest({
    required double amount,
    int? cardId,
    String? cardNumber,
    String? cardHolder,
    String? comment,
  }) async {
    final response = await _dio.post('/payouts/', data: {
      'amount': amount,
      if (cardId != null) 'card_id': cardId,
      if (cardNumber != null) 'card_number': cardNumber,
      if (cardHolder != null && cardHolder.isNotEmpty) 'card_holder': cardHolder,
      if (comment != null && comment.isNotEmpty) 'comment': comment,
    });
    return PayoutRequestModel.fromJson(response.data as Map<String, dynamic>);
  }
}
