import 'dart:io' show Platform;

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/widgets/h_icon.dart';
import '../../../core/widgets/phone_input_field.dart';
import '../data/go_api.dart';
import 'go_widgets.dart';

/// Taklif matni: haydovchi — haydovchini, mijoz — mijozni chaqiradi.
String goInviteText(GoSummary s, String link) => [
  (s.isDriver ? 'go.invite_driver' : 'go.invite_client').tr(),
  link,
  'go.invite_news'.tr(args: [s.channel]),
].where((x) => x.isNotEmpty).join('\n\n');

Future<void> openGoUrl(BuildContext context, String url) async {
  var ok = false;
  try {
    ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  } catch (_) {}
  if (!ok && context.mounted) goSnack(context, 'go.open_failed'.tr());
}

/// Taklif yuborildi, lekin Go faqat ro'yxatdan o'tgach keladi — «Kutilmoqda».
Future<void> showGoSent(BuildContext context, int amount) => showGoSheet<void>(
  context,
  (c) => Column(
    children: [
      const GoCoin(size: 72),
      const SizedBox(height: 14),
      Text('go.sent_title'.tr(), style: AppTypography.h2, textAlign: TextAlign.center),
      const SizedBox(height: 10),
      GoChip.wait('go.waiting_amount'.tr(args: ['$amount'])),
      const SizedBox(height: 12),
      Text('go.sent_text'.tr(), style: AppTypography.subtitle, textAlign: TextAlign.center),
      const SizedBox(height: 20),
      GoButton('go.ok'.tr(), onPressed: () => Navigator.of(c).pop()),
    ],
  ),
);

Future<void> inviteByTelegram(BuildContext context, GoSummary s) async {
  final amount = s.amounts['invite_tg'] ?? 0;
  final go = await showGoSheet<bool>(
    context,
    (c) => Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const GoRoundIcon(Icons.telegram, color: GoColors.telegram),
            const SizedBox(width: 12),
            Expanded(child: Text('go.tg_title'.tr(), style: AppTypography.h3)),
          ],
        ),
        const SizedBox(height: 10),
        GoStep(1, 'go.tg_step1'.tr()),
        GoStep(2, 'go.tg_step2'.tr()),
        GoStep(3, 'go.tg_step3'.tr(args: ['$amount'])),
        const SizedBox(height: 14),
        GoButton('go.tg_open'.tr(), color: GoColors.telegram, onPressed: () => Navigator.of(c).pop(true)),
      ],
    ),
  );
  if (go != true || !context.mounted) return;
  final text = goInviteText(s, '').trim();
  await openGoUrl(
    context,
    'https://t.me/share/url?url=${Uri.encodeComponent(s.linkTg)}&text=${Uri.encodeComponent(text)}',
  );
  if (context.mounted) await showGoSent(context, amount);
}

class GoSmsPage extends StatefulWidget {
  const GoSmsPage({super.key, required this.summary});
  final GoSummary summary;

  @override
  State<GoSmsPage> createState() => _GoSmsPageState();
}

class _GoSmsPageState extends State<GoSmsPage> {
  final _ctrl = TextEditingController();
  final _form = GlobalKey<FormState>();
  List<String> _recent = const [];

  @override
  void initState() {
    super.initState();
    GoContacts.recent().then((l) => mounted ? setState(() => _recent = l) : null);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _pick() async {
    final raw = await GoContacts.pick();
    if (raw == null || !mounted) return;
    final d = normalizeUzbekPhoneDigits(raw);
    if (d.length != 9) return goSnack(context, 'promo.phone_invalid'.tr());
    setState(() => _ctrl.text = d);
  }

  Future<void> _send() async {
    if (!_form.currentState!.validate()) return;
    final d = normalizeUzbekPhoneDigits(_ctrl.text);
    final s = widget.summary;
    var ok = false;
    try {
      ok = await launchUrl(goSmsUri(d, goInviteText(s, s.linkSms), ios: !kIsWeb && Platform.isIOS));
    } catch (_) {}
    if (!mounted) return;
    if (!ok) return goSnack(context, 'go.open_failed'.tr());
    await GoContacts.remember(d);
    final l = await GoContacts.recent();
    if (!mounted) return;
    setState(() {
      _recent = l;
      _ctrl.clear();
    });
    await showGoSent(context, s.amounts['invite_sms'] ?? 0);
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.summary;
    return Scaffold(
      backgroundColor: GoColors.page,
      body: Column(
        children: [
          GoHeader(
            title: 'go.sms_title'.tr(),
            child: Text(
              'go.sms_hint'.tr(args: ['${s.amounts['invite_sms'] ?? 0}']),
              style: AppTypography.bodyM.copyWith(color: Colors.white70),
            ),
          ),
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                GoCard(
                  child: Form(
                    key: _form,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        PhoneInputField(
                          controller: _ctrl,
                          validator: (v) =>
                              normalizeUzbekPhoneDigits(v ?? '').length == 9 ? null : 'promo.phone_invalid'.tr(),
                        ),
                        if (GoContacts.canPick)
                          Align(
                            alignment: Alignment.centerLeft,
                            child: TextButton.icon(
                              onPressed: _pick,
                              icon: const HIcon(Icons.person_rounded, size: 20, color: AppPalette.brand),
                              label: Text('go.pick_contact'.tr()),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
                GoPreview(text: goInviteText(s, s.linkSms)),
                if (_recent.isNotEmpty) ...[
                  Padding(
                    padding: const EdgeInsets.fromLTRB(4, 8, 4, 8),
                    child: Text('go.recent'.tr(), style: AppTypography.bodyMMedium),
                  ),
                  for (final d in _recent)
                    GoCard(
                      onTap: () => setState(() => _ctrl.text = d),
                      child: Row(
                        children: [
                          const GoRoundIcon(Icons.person_rounded, size: 36),
                          const SizedBox(width: 12),
                          Expanded(child: Text('+998 $d', style: AppTypography.bodyM)),
                          GoChip.wait('go.sent'.tr()),
                        ],
                      ),
                    ),
                ],
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: GoButton('go.sms_send'.tr(), onPressed: _send),
      ),
    );
  }
}

/// Do'stga boradigan xabar qanday ko'rinishini ko'rsatadi.
class GoPreview extends StatelessWidget {
  const GoPreview({super.key, required this.text});
  final String text;

  @override
  Widget build(BuildContext context) => GoCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('go.preview'.tr(), style: AppTypography.captionS),
        const SizedBox(height: 8),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(color: AppPalette.brandSubtle, borderRadius: BorderRadius.circular(14)),
          child: Text(text, style: AppTypography.bodyM),
        ),
      ],
    ),
  );
}
