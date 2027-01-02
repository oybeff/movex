import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';

/// Go ekranlarining ranglari — Шерзодбек maketi (31.12.2026). Faqat shu modulda.
abstract final class GoColors {
  static const navy = AppPrimitives.navy900;
  static const gold = AppPrimitives.yellow400;
  static const goldDark = Color(0xFFD9A514);
  static const page = Color(0xFFEEF3FA);
  static const okBg = Color(0xFFE6F4EA);
  static const ok = Color(0xFF1D6B37);
  static const waitBg = Color(0xFFFFF1D6);
  static const wait = Color(0xFF9A5B00);
  static const telegram = Color(0xFF1677AD);
  static const instagram = Color(0xFFC13584);
}

/// Oltin tanga «Go».
class GoCoin extends StatelessWidget {
  const GoCoin({super.key, this.size = 28});
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    alignment: Alignment.center,
    decoration: BoxDecoration(
      shape: BoxShape.circle,
      gradient: const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [GoColors.gold, GoColors.goldDark],
      ),
      border: Border.all(color: Colors.white.withValues(alpha: .55), width: size / 18),
    ),
    child: Text(
      'Go',
      textScaler: TextScaler.noScaling,
      style: TextStyle(
        fontFamily: AppTypography.fontFamily,
        fontSize: size * .38,
        fontWeight: FontWeight.w800,
        height: 1,
        color: GoColors.navy,
      ),
    ),
  );
}

/// To'q ko'k shapka: orqaga, sarlavha va (bo'lsa) pastdagi qism.
class GoHeader extends StatelessWidget {
  const GoHeader({super.key, required this.title, this.child, this.action});
  final String title;
  final Widget? child;
  final Widget? action;

  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: const BorderRadius.vertical(bottom: Radius.circular(34)),
    child: ColoredBox(
      color: GoColors.navy,
      child: Stack(
        children: [
          Positioned(right: -50, top: -40, child: _circle(180)),
          Positioned(left: -70, bottom: -90, child: _circle(200)),
          SafeArea(
            bottom: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(8, 4, 8, 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      IconButton(
                        tooltip: MaterialLocalizations.of(context).backButtonTooltip,
                        onPressed: () => Navigator.of(context).maybePop(),
                        icon: const HIcon(Icons.arrow_back_rounded, color: Colors.white),
                      ),
                      Expanded(
                        child: Text(
                          title,
                          style: AppTypography.h3.copyWith(color: Colors.white),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      ?action,
                    ],
                  ),
                  if (child != null) Padding(padding: const EdgeInsets.fromLTRB(12, 8, 12, 0), child: child),
                ],
              ),
            ),
          ),
        ],
      ),
    ),
  );

  static Widget _circle(double d) => Container(
    width: d,
    height: d,
    decoration: BoxDecoration(shape: BoxShape.circle, color: AppPalette.brand.withValues(alpha: .28)),
  );
}

/// Shapka + yuklanish / xato / mazmun. [builder] — shapka ostidagi qatorlar.
class GoScaffold<T> extends StatelessWidget {
  const GoScaffold({
    super.key,
    required this.title,
    required this.data,
    required this.error,
    required this.onRefresh,
    required this.builder,
    this.header,
    this.action,
    this.bottom,
  });
  final String title;
  final T? data;
  final Object? error;
  final Future<void> Function() onRefresh;
  final List<Widget> Function(T data) builder;
  final Widget? header;
  final Widget? action;
  final Widget? bottom;

  @override
  Widget build(BuildContext context) {
    final d = data;
    return Scaffold(
      backgroundColor: GoColors.page,
      bottomNavigationBar: bottom,
      body: Column(
        children: [
          GoHeader(title: title, action: action, child: header),
          Expanded(
            child: d == null && error == null
                ? const Center(child: CircularProgressIndicator())
                : RefreshIndicator(
                    onRefresh: onRefresh,
                    child: ListView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: EdgeInsets.fromLTRB(16, 16, 16, 24 + MediaQuery.paddingOf(context).bottom),
                      children: d != null
                          ? builder(d)
                          : [
                              const SizedBox(height: 60),
                              Text(getErrorMessage(error), textAlign: TextAlign.center, style: AppTypography.bodyM),
                              const SizedBox(height: 16),
                              Center(
                                child: TextButton(onPressed: onRefresh, child: Text('go.retry'.tr())),
                              ),
                            ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

class GoCard extends StatelessWidget {
  const GoCard({super.key, required this.child, this.onTap, this.padding = const EdgeInsets.all(14), this.color});
  final Widget child;
  final VoidCallback? onTap;
  final EdgeInsets padding;
  final Color? color;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: Material(
      color: color ?? AppPalette.surface,
      borderRadius: BorderRadius.circular(18),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(padding: padding, child: child),
      ),
    ),
  );
}

/// «+5 Go», «Kutilmoqda», «Tugadi»…
class GoChip extends StatelessWidget {
  const GoChip(this.text, {super.key, this.bg = GoColors.okBg, this.fg = GoColors.ok});
  const GoChip.wait(this.text, {super.key}) : bg = GoColors.waitBg, fg = GoColors.wait;
  const GoChip.bad(this.text, {super.key}) : bg = AppPalette.dangerSubtle, fg = AppPalette.textDanger;
  const GoChip.muted(this.text, {super.key}) : bg = AppPalette.page, fg = AppPalette.textSecondary;
  final String text;
  final Color bg, fg;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
    decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(AppRadius.full)),
    child: Text(
      text,
      style: AppTypography.captionS.copyWith(color: fg, fontWeight: FontWeight.w700),
    ),
  );
}

class GoRoundIcon extends StatelessWidget {
  const GoRoundIcon(this.icon, {super.key, this.color = AppPalette.brand, this.size = 42});
  final IconData icon;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    alignment: Alignment.center,
    decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(size * .32)),
    child: HIcon(icon, color: color, size: size * .52),
  );
}

/// Asosiy tugma: [busy] paytida bosilmaydi.
class GoButton extends StatelessWidget {
  const GoButton(
    this.text, {
    super.key,
    required this.onPressed,
    this.busy = false,
    this.color = AppPalette.brand,
    this.dark = false,
  });
  final String text;
  final VoidCallback? onPressed;
  final bool busy, dark;
  final Color color;

  @override
  Widget build(BuildContext context) => SizedBox(
    width: double.infinity,
    height: AppSpacing.buttonHeight,
    child: FilledButton(
      style: FilledButton.styleFrom(
        backgroundColor: color,
        foregroundColor: dark ? GoColors.navy : Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.button)),
      ),
      onPressed: busy ? null : onPressed,
      child: busy
          ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
          : Text(
              text,
              textAlign: TextAlign.center,
              style: AppTypography.button.copyWith(color: dark ? GoColors.navy : Colors.white),
            ),
    ),
  );
}

/// Pastki oyna — hamma Go ekranlarida bir xil.
Future<T?> showGoSheet<T>(BuildContext context, WidgetBuilder builder) => showModalBottomSheet<T>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  backgroundColor: AppPalette.surface,
  shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
  builder: (c) => SafeArea(
    child: SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(c).bottom),
      child: builder(c),
    ),
  ),
);

/// Raqamlangan qadam (Telegram oynasi).
class GoStep extends StatelessWidget {
  const GoStep(this.n, this.text, {super.key, this.done = false, this.trailing});
  final int n;
  final String text;
  final bool done;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 8),
    child: Row(
      children: [
        CircleAvatar(
          radius: 15,
          backgroundColor: done ? GoColors.okBg : AppPalette.brandSubtle,
          child: done
              ? const HIcon(Icons.check_rounded, size: 16, color: GoColors.ok)
              : Text('$n', style: AppTypography.bodyMMedium.copyWith(color: AppPalette.textBrand)),
        ),
        const SizedBox(width: 12),
        Expanded(child: Text(text, style: AppTypography.bodyM)),
        ?trailing,
      ],
    ),
  );
}

void goSnack(BuildContext context, String text) => ScaffoldMessenger.of(context)
  ..hideCurrentSnackBar()
  ..showSnackBar(SnackBar(content: Text(text)));
