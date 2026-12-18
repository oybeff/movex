import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../../core/services/user_service.dart';
import '../../../../core/theme/app_tokens.dart';
import '../../../../core/utils/error_handler.dart';

/// «Kodlar emailga kelsin»: у тех, кто зарегистрировался до 16.12.2026, почты
/// нет, и код входа всё время уходил по SMS — человек решал, что почта «не
/// работает» (Шерзодбек 18.12.2026: «faqat gmail qoldi»).
///
/// Показывается после входа, если почта пустая; «Keyinroq» — снова через
/// три дня. Ошибся в адресе — на экране кода есть «SMS orqali olish».
class EmailPrompt {
  EmailPrompt._();

  static const _key = 'email_prompt_at';
  static bool _open = false;

  static Future<void> maybeShow(BuildContext context) async {
    if (_open) return;
    _open = true;
    try {
      final prefs = await SharedPreferences.getInstance();
      final last = DateTime.tryParse(prefs.getString(_key) ?? '');
      if (last != null && DateTime.now().difference(last).inDays < 3) return;
      final me = await UserService().getCurrentUser();
      if ((me.email ?? '').isNotEmpty || !context.mounted) return;
      // Поверх другого экрана (входящий заказ, карта адреса) не лезем
      if (ModalRoute.of(context)?.isCurrent != true) return;
      await prefs.setString(_key, DateTime.now().toIso8601String());
      if (!context.mounted) return;
      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        backgroundColor: AppPalette.surface,
        shape: const RoundedRectangleBorder(
            borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.xl))),
        builder: (_) => const _EmailSheet(),
      );
    } catch (_) {
      // Нет сети — спросим в следующий раз
    } finally {
      _open = false;
    }
  }
}

class _EmailSheet extends StatefulWidget {
  const _EmailSheet();

  @override
  State<_EmailSheet> createState() => _EmailSheetState();
}

class _EmailSheetState extends State<_EmailSheet> {
  final _email = TextEditingController();
  bool _busy = false;
  String? _error;

  static final _re = RegExp(r'^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$');

  @override
  void dispose() {
    _email.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final email = _email.text.trim();
    if (!_re.hasMatch(email)) {
      setState(() => _error = 'taxi.email_invalid'.tr());
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await UserService().updateCurrentUser(email: email);
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      Navigator.of(context).pop();
      messenger.showSnackBar(SnackBar(content: Text('email_prompt.saved'.tr())));
    } catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _error = getErrorMessage(e);
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
        child: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.gutter),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('email_prompt.title'.tr(), style: AppTypography.h2),
                const SizedBox(height: 6),
                Text('email_prompt.body'.tr(), style: AppTypography.subtitle),
                const SizedBox(height: 16),
                TextField(
                  controller: _email,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.email],
                  autocorrect: false,
                  onSubmitted: (_) => _save(),
                  decoration: InputDecoration(labelText: 'Email', hintText: 'ism@gmail.com', errorText: _error),
                ),
                const SizedBox(height: 16),
                ElevatedButton(onPressed: _busy ? null : _save, child: Text('taxi.save'.tr())),
                TextButton(
                  onPressed: _busy ? null : () => Navigator.of(context).pop(),
                  child: Text('email_prompt.later'.tr()),
                ),
              ],
            ),
          ),
        ),
      );
}
