import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../models/notification_model.dart';
import '../theme/app_tokens.dart';

/// Уведомление целиком: в списке текст обрезан до двух строк, и прочитать
/// объявление из админки было негде (Шерзодбек 28.12.2026).
/// [onOrder] — кнопка «к заказу», если уведомление о заказе.
Future<void> showNotificationSheet(BuildContext context, NotificationModel n, {VoidCallback? onOrder}) {
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: AppPalette.surface,
    builder: (sheet) => SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(sheet).height * .75),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(AppSpacing.gutter, 0, AppSpacing.gutter, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(n.displayTitle, style: AppTypography.h3),
              const SizedBox(height: 4),
              Text(DateFormat('dd.MM.yyyy HH:mm').format(n.createdAt.toLocal()), style: AppTypography.captionS),
              if ((n.body ?? '').isNotEmpty) ...[
                const SizedBox(height: 14),
                SelectableText(n.body!, style: AppTypography.bodyM),
              ],
              if (onOrder != null) ...[
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: () {
                    Navigator.of(sheet).pop();
                    onOrder();
                  },
                  child: Text('notifications.open_orders'.tr()),
                ),
              ],
            ],
          ),
        ),
      ),
    ),
  );
}
