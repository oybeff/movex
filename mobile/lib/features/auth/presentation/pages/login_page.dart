import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:easy_localization/easy_localization.dart';
import 'package:go_router/go_router.dart';
import 'package:movex_go/core/theme/app_tokens.dart';
import 'package:movex_go/core/widgets/phone_input_field.dart';
import 'package:movex_go/features/auth/data/repositories/auth_repository.dart';
import 'package:movex_go/core/utils/error_handler.dart';
import 'package:movex_go/features/auth/presentation/widgets/auth_header.dart';
import 'package:movex_go/features/auth/presentation/widgets/auth_ui.dart';

/// Ekran: telefon raqamini kiritish.
///
/// Ko'rinishi ikkinchi maketdan (mijoz fayli, «A1–A3 · Telefon»): tepada
/// logotip va til tugmasi, sarlavha, bitta maydon — "+998" uning ichida,
/// ajratgich chiziq bilan. Raqam to'liq bo'lmaguncha tugma o'chiq va ustida
/// "Raqamni to'liq kiriting" turadi. Xato — maydon ostida, oyna emas.
///
/// Mantiq o'zgarmagan — o'sha [AuthRepository.sendOTP] va o'sha yo'nalish
/// `/otp-verification` ga. Yangi raqamni kod ekrani o'zi ro'yxatdan
/// o'tkazishga olib boradi, shuning uchun "Ro'yxatdan o'tish" havolasi
/// maketdagidek olib tashlandi: yo'l bitta («bitta oqim»).
class LoginPage extends StatefulWidget {
  const LoginPage({super.key, this.role});

  /// Boshida tanlangan rol ('client' yoki 'owner').
  ///
  /// Kirishga TA'SIR QILMAYDI: mavjud odamning roli serverdan keladi.
  /// U faqat ro'yxatdan o'tishga uzatiladi — shu ekran orqali o'tiladi.
  final String? role;

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _phoneCtrl = TextEditingController();
  final _focus = FocusNode();
  final _emailCtrl = TextEditingController();

  /// Server «need_email» dedi — raqam yangi: kod emailga, email so'raymiz
  /// (Шерзодбек 15.12.2026: sukut bo'yicha email, SMS — zaxira).
  bool _askEmail = false;
  final AuthRepository _authRepository = AuthRepository();

  bool _loading = false;

  /// Maydon ostidagi xato matni. `null` — xato yo'q.
  String? _error;

  @override
  void initState() {
    super.initState();
    _focus.addListener(() => setState(() {}));
    _phoneCtrl.addListener(() {
      // Odam raqamni tuzata boshlasa, eski xato endi to'g'ri emas.
      if (_error != null) _error = null;
      // Boshqa raqam — email so'rovi ham eskirdi
      if (_askEmail) _askEmail = false;
      setState(() {});
    });
    _emailCtrl.addListener(() {
      if (_error != null) _error = null;
      setState(() {});
    });
  }

  @override
  void dispose() {
    _phoneCtrl.dispose();
    _focus.dispose();
    _emailCtrl.dispose();
    super.dispose();
  }

  bool get _phoneOk => normalizeUzbekPhoneDigits(_phoneCtrl.text).length == 9;

  static final _emailRe = RegExp(r'^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$');

  bool get _emailOk => _emailRe.hasMatch(_emailCtrl.text.trim());

  bool get _complete => _phoneOk && (!_askEmail || _emailOk);

  Future<void> _sendOTP({bool viaSms = false}) async {
    // Raqam [normalizeUzbekPhoneDigits] orqali ajratiladi, ya'ni qo'yilgan
    // "+998901234567" ham to'g'ri tushuniladi.
    if (_loading || !_phoneOk || (!viaSms && !_complete)) return;

    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final r = await _authRepository.sendOTP(
        phone: _phoneCtrl.text.trim(),
        language: context.locale.languageCode,
        channel: viaSms ? 'sms' : 'auto',
        email: _askEmail && !viaSms ? _emailCtrl.text.trim() : null,
      );

      if (!mounted) return;
      if (r['need_email'] == true) {
        setState(() => _askEmail = true);
        return;
      }

      context.push('/otp-verification', extra: {
        'phoneNumber': formatPhoneNumber(_phoneCtrl.text.trim()),
        'isRegistration': false,
        // Rol ham uzatiladi: raqam yangi bo'lsa, kod ekrani odamni
        // ro'yxatdan o'tkazishga olib boradi va unga rol kerak.
        'role': widget.role,
        'channel': r['channel'],
        'destination': r['destination'],
      });
    } catch (e) {
      if (!mounted) return;
      // Maketda xato oynada emas, maydon ostida (A3).
      setState(() => _error = getErrorMessage(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: const SystemUiOverlayStyle(
        statusBarColor: Colors.transparent,
        statusBarBrightness: Brightness.light,
        statusBarIconBrightness: Brightness.dark,
        systemNavigationBarColor: AppPalette.surface,
        systemNavigationBarIconBrightness: Brightness.dark,
      ),
      child: Scaffold(
        backgroundColor: AppPalette.surface,
        body: SafeArea(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Orqaga yo'l faqat qaytadigan joy bo'lsa: aks holda iPhone da
              // rol tanlashga qaytishning umuman iloji yo'q edi.
              AuthHeader(
                onBack: Navigator.of(context).canPop()
                    ? () => Navigator.of(context).maybePop()
                    : null,
              ),
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(
                    AppSpacing.gutter,
                    AppSpacing.lg,
                    AppSpacing.gutter,
                    0,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('auth.phone_title'.tr(), style: authTitleStyle),
                      const SizedBox(height: AppSpacing.sm),
                      Text('auth.phone_subtitle'.tr(), style: authSubtitleStyle),
                      const SizedBox(height: AppSpacing.xl),
                      _buildField(),
                      if (_askEmail) ...[
                        const SizedBox(height: AppSpacing.lg),
                        Text('auth.email_title'.tr(), style: AppTypography.bodyMMedium),
                        const SizedBox(height: 4),
                        Text('auth.email_hint'.tr(), style: authSubtitleStyle),
                        const SizedBox(height: AppSpacing.sm),
                        _buildEmailField(),
                      ],
                      if (_error != null) ...[
                        const SizedBox(height: 6),
                        AuthFieldError(_error!),
                      ],
                    ],
                  ),
                ),
              ),
              _buildBottom(),
            ],
          ),
        ),
      ),
    );
  }

  /// Maket: "Auth/Telefon input" — 56 px, radius lg, ichida "+998",
  /// ajratgich va raqam. Bo'sh — kulrang; fokusda — oq, ko'k ramka;
  /// xatoda — pushti fon, qizil ramka.
  Widget _buildField() {
    final focused = _focus.hasFocus;
    final hasError = _error != null;
    final Color bg;
    final Border? border;
    if (hasError) {
      bg = AppPalette.dangerSubtle;
      border = Border.all(color: AppPalette.borderDanger, width: 1.5);
    } else if (focused) {
      bg = AppPalette.surface;
      border = Border.all(color: AppPalette.borderFocus, width: 1.5);
    } else {
      bg = AppPalette.page;
      border = null;
    }

    return GestureDetector(
      onTap: _focus.requestFocus,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        height: AppSpacing.fieldHeight,
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(AppRadius.lg),
          border: border,
        ),
        child: Row(
          children: [
            Text('+998', style: _fieldText.copyWith(fontWeight: FontWeight.w600)),
            const SizedBox(width: AppSpacing.md),
            Container(width: 1, height: 24, color: AppPalette.borderDefault),
            const SizedBox(width: AppSpacing.md),
            Expanded(
              child: PhoneInputField(
                controller: _phoneCtrl,
                focusNode: _focus,
                autofocus: true,
                // "+998" maydon ichida, chap tomonda — matnda takrorlanmaydi.
                showInlinePrefix: false,
                groupDigits: true,
                style: _fieldText,
                cursorColor: AppPalette.brand,
                validator: (_) => null,
                onSubmitted: _sendOTP,
                decoration: InputDecoration(
                  hintText: '00 000 00 00',
                  hintStyle: _fieldText.copyWith(
                    color: AppPalette.textPlaceholder,
                    fontWeight: FontWeight.w400,
                  ),
                  filled: false,
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  errorBorder: InputBorder.none,
                  focusedErrorBorder: InputBorder.none,
                  isCollapsed: true,
                  // minHeight 56 из темы растягивал поле, и текст стоял у верхнего края
                  constraints: const BoxConstraints(),
                  contentPadding: EdgeInsets.zero,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildEmailField() => Container(
        height: AppSpacing.fieldHeight,
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
        decoration: BoxDecoration(
          color: AppPalette.surface,
          borderRadius: BorderRadius.circular(AppRadius.lg),
          border: Border.all(color: AppPalette.borderFocus, width: 1.5),
        ),
        alignment: Alignment.centerLeft,
        child: TextField(
          controller: _emailCtrl,
          autofocus: true,
          keyboardType: TextInputType.emailAddress,
          autocorrect: false,
          textInputAction: TextInputAction.done,
          onSubmitted: (_) => _sendOTP(),
          style: _fieldText,
          cursorColor: AppPalette.brand,
          decoration: InputDecoration(
            hintText: 'example@gmail.com',
            hintStyle: _fieldText.copyWith(color: AppPalette.textPlaceholder, fontWeight: FontWeight.w400),
            filled: false,
            border: InputBorder.none,
            enabledBorder: InputBorder.none,
            focusedBorder: InputBorder.none,
            isCollapsed: true,
            constraints: const BoxConstraints(),
            contentPadding: EdgeInsets.zero,
          ),
        ),
      );

  static const TextStyle _fieldText = TextStyle(
    fontFamily: AppTypography.fontFamily,
    fontSize: 16,
    fontWeight: FontWeight.w500,
    color: AppPalette.textPrimary,
  );

  Widget _buildBottom() {
    final enabled = _complete && !_loading;
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AppSpacing.gutter,
        AppSpacing.sm,
        AppSpacing.gutter,
        AppSpacing.md,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Maket A1: tugma nega o'chiqligi shu yerda yozilgan.
          if (!_complete) ...[
            Text(
              !_phoneOk ? 'auth.enter_full_phone'.tr() : 'auth.enter_email'.tr(),
              style: AppTypography.captionS,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AppSpacing.sm),
          ],
          AuthPrimaryButton(
            label: _askEmail ? 'auth.get_code_email'.tr() : 'auth.get_code'.tr(),
            loading: _loading,
            onPressed: enabled ? () => _sendOTP() : null,
          ),
          // Zaxira: email bo'lmasa yoki xohlamasa — SMS
          if (_askEmail && !_loading)
            TextButton(
              onPressed: () => _sendOTP(viaSms: true),
              child: Text('auth.send_by_sms'.tr()),
            ),
        ],
      ),
    );
  }
}
