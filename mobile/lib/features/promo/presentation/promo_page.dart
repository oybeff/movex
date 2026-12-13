import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../../core/widgets/h_icon.dart';

import '../../../core/constants/app_config.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/phone_input_field.dart';
import '../data/promo_api.dart';

/// «Do'stingizni taklif qiling — sovg'alar yutib oling!» (mijoz) va
/// «Tanishlaringizni MovexGo'ga taklif qiling…» (haydovchi) — Шерзодбек
/// 08.12.2026. Bitta ekran, guruhni server aytadi (`/promo/me`): mijoz
/// faqat mijozlar aksiyasini, haydovchi faqat haydovchilarnikini ko'radi.
class PromoPage extends StatefulWidget {
  const PromoPage({super.key});

  @override
  State<PromoPage> createState() => _PromoPageState();
}

class _PromoPageState extends State<PromoPage> {
  final _api = PromoApi();
  PromoMe? _me;
  List<PromoDraw> _draws = const [];
  Object? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final me = await _api.me();
      List<PromoDraw> draws = const [];
      try {
        draws = await _api.winners();
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _me = me;
        _draws = draws;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e;
        _loading = false;
      });
    }
  }

  String _shareText(PromoMe m) => (m.isDriver ? 'promo.share_text_driver' : 'promo.share_text_client')
      .tr(args: [m.code, m.link]);

  Future<void> _telegram() async {
    final m = _me!;
    final uri = Uri.parse('https://t.me/share/url').replace(queryParameters: {
      'url': m.link,
      'text': _shareText(m),
    });
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication) && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('promo.telegram_missing'.tr())));
    }
  }

  void _copy() {
    Clipboard.setData(ClipboardData(text: _me!.link));
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('promo.copied'.tr())));
  }

  Future<void> _sms() async {
    final ctrl = TextEditingController();
    final formKey = GlobalKey<FormState>();
    var busy = false;
    final left = await showModalBottomSheet<int>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppPalette.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, 16 + MediaQuery.of(ctx).viewInsets.bottom),
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('promo.sms_title'.tr(), style: AppTypography.h2),
                const SizedBox(height: 6),
                Text('promo.sms_hint'.tr(args: ['${_me!.smsLeft}']), style: AppTypography.subtitle),
                const SizedBox(height: 16),
                PhoneInputField(
                  controller: ctrl,
                  validator: (v) => normalizeUzbekPhoneDigits(v ?? '').length == 9 ? null : 'promo.phone_invalid'.tr(),
                ),
                const SizedBox(height: 16),
                SizedBox(
                  height: 52,
                  child: FilledButton(
                    style: FilledButton.styleFrom(
                      backgroundColor: AppPalette.brand,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                    ),
                    onPressed: busy
                        ? null
                        : () async {
                            if (!formKey.currentState!.validate()) return;
                            setSheet(() => busy = true);
                            try {
                              final n = await _api.inviteSms('998${normalizeUzbekPhoneDigits(ctrl.text)}');
                              if (ctx.mounted) Navigator.of(ctx).pop(n);
                            } catch (e) {
                              setSheet(() => busy = false);
                              if (mounted) {
                                ScaffoldMessenger.of(context)
                                    .showSnackBar(SnackBar(content: Text(getErrorMessage(e))));
                              }
                            }
                          },
                    child: busy
                        ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white))
                        : Text('promo.sms_send'.tr(), style: AppTypography.button.copyWith(color: AppPalette.textOnBrand)),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (left != null && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('promo.sms_sent'.tr())));
      _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    final m = _me;
    return Scaffold(
      backgroundColor: AppPalette.page,
      appBar: AppBar(
        backgroundColor: AppPalette.page,
        surfaceTintColor: Colors.transparent,
        title: Text('promo.title'.tr()),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null || m == null
              ? _errorView()
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
                    children: [
                      _hero(m),
                      const SizedBox(height: 12),
                      _invite(m),
                      const SizedBox(height: 12),
                      _stats(m),
                      if (m.isLeaderboard) ...[
                        const SizedBox(height: 12),
                        _leaderboard(m),
                      ],
                      // «Ball» rejimida chipta kodlari ma'nosiz — faqat kutayotgan ballar
                      if ((!m.isLeaderboard && m.tickets.isNotEmpty) || m.ticketsWaiting > 0) ...[
                        const SizedBox(height: 12),
                        _tickets(m),
                      ],
                      if (m.campaign != null && m.campaign!.prizes.isNotEmpty) ...[
                        const SizedBox(height: 20),
                        Text('promo.prizes'.tr(), style: AppTypography.h3),
                        const SizedBox(height: 10),
                        _prizes(m.campaign!),
                      ],
                      const SizedBox(height: 20),
                      _rules(m),
                      if (_draws.isNotEmpty) ...[
                        const SizedBox(height: 20),
                        Text('promo.past_winners'.tr(), style: AppTypography.h3),
                        const SizedBox(height: 10),
                        for (final d in _draws) _draw(d),
                      ],
                    ],
                  ),
                ),
    );
  }

  Widget _errorView() => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(getErrorMessage(_error), textAlign: TextAlign.center, style: AppTypography.subtitle),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: _load, child: Text('promo.retry'.tr())),
          ]),
        ),
      );

  Widget _card({required Widget child, EdgeInsets padding = const EdgeInsets.all(16)}) => Container(
        padding: padding,
        decoration: BoxDecoration(color: AppPalette.surface, borderRadius: BorderRadius.circular(16)),
        child: child,
      );

  Widget _hero(PromoMe m) {
    final c = m.campaign;
    final days = c == null ? 0 : c.endsAt.difference(DateTime.now()).inDays;
    final key = (c?.isLeaderboard ?? false) ? 'promo.ends_leaderboard' : 'promo.ends';
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
          colors: [Color(0xFF316DC8), Color(0xFF1E4C9A)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const HIcon(Icons.card_giftcard_rounded, color: Colors.white, size: 32),
          const SizedBox(height: 10),
          Text(
            (m.isDriver ? 'promo.headline_driver' : 'promo.headline_client').tr(),
            style: AppTypography.h2.copyWith(color: Colors.white),
          ),
          const SizedBox(height: 8),
          if (c != null) ...[
            Text(c.title, style: AppTypography.bodyMMedium.copyWith(color: Colors.white)),
            if ((c.description ?? '').isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(c.description!, style: AppTypography.captionS.copyWith(color: Colors.white70)),
            ],
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(10)),
              child: Text(
                c.started
                    ? key.tr(args: [DateFormat('dd.MM.yyyy HH:mm').format(c.endsAt), '${days < 0 ? 0 : days}'])
                    : 'promo.starts'.tr(args: [DateFormat('dd.MM.yyyy').format(c.startsAt)]),
                style: AppTypography.captionSemibold.copyWith(color: Colors.white),
              ),
            ),
          ] else
            Text('promo.no_campaign'.tr(), style: AppTypography.captionS.copyWith(color: Colors.white70)),
        ],
      ),
    );
  }

  Widget _invite(PromoMe m) => _card(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('promo.your_code'.tr(), style: AppTypography.captionS),
            const SizedBox(height: 6),
            Row(children: [
              Expanded(
                child: Text(m.code,
                    style: AppTypography.h1.copyWith(letterSpacing: 3, fontFeatures: const [FontFeature.tabularFigures()])),
              ),
              IconButton(onPressed: _copy, icon: const HIcon(Icons.copy_rounded), tooltip: 'promo.copy'.tr()),
            ]),
            Text(m.link, style: AppTypography.captionS.copyWith(color: AppPalette.textBrand)),
            const SizedBox(height: 14),
            Row(children: [
              Expanded(
                child: _action(Icons.send_rounded, 'promo.via_telegram'.tr(), _telegram, const Color(0xFF229ED9)),
              ),
              const SizedBox(width: 10),
              Expanded(child: _action(Icons.sms_outlined, 'promo.via_sms'.tr(), _sms, AppPalette.brand)),
            ]),
          ],
        ),
      );

  Widget _action(IconData icon, String label, VoidCallback onTap, Color color) => SizedBox(
        height: 48,
        child: FilledButton.icon(
          style: FilledButton.styleFrom(
            backgroundColor: color,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
          onPressed: onTap,
          icon: HIcon(icon, size: 18),
          label: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
        ),
      );

  Widget _stats(PromoMe m) => Row(children: [
        Expanded(child: _stat('${m.invited}', 'promo.stat_invited'.tr())),
        const SizedBox(width: 10),
        Expanded(child: _stat('${m.confirmed}', 'promo.stat_confirmed'.tr())),
        const SizedBox(width: 10),
        Expanded(
          child: m.isLeaderboard
              ? _stat('${m.points}', 'promo.stat_points'.tr())
              : _stat('${m.tickets.length}', 'promo.stat_tickets'.tr()),
        ),
      ]);

  /// «Eng ko'p ball» rejimi: mening o'rnim va top-5 (ism «Ism F.», server beradi).
  Widget _leaderboard(PromoMe m) => _card(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const HIcon(Icons.emoji_events_rounded, color: AppPalette.brand, size: 22),
            const SizedBox(width: 8),
            Expanded(child: Text('promo.leaderboard_title'.tr(), style: AppTypography.bodyMMedium)),
            if (m.rank != null)
              Text('promo.my_rank'.tr(args: ['${m.rank}']),
                  style: AppTypography.captionSemibold.copyWith(color: AppPalette.textBrand)),
          ]),
          const SizedBox(height: 10),
          if (m.rank == null) ...[
            Text('promo.no_rank'.tr(), style: AppTypography.captionS),
            if (m.leaders.isNotEmpty) const SizedBox(height: 10),
          ],
          for (final l in m.leaders)
            Container(
              margin: const EdgeInsets.only(bottom: 6),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: l.me ? AppPalette.brandSubtle : Colors.transparent,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Row(children: [
                SizedBox(width: 28, child: Text('${l.place}.', style: AppTypography.captionSemibold)),
                Expanded(
                  child: Text(l.me ? '${l.name} · ${'promo.you'.tr()}' : l.name,
                      style: AppTypography.body, maxLines: 1, overflow: TextOverflow.ellipsis),
                ),
                Text('promo.points_short'.tr(args: ['${l.points}']), style: AppTypography.captionSemibold),
              ]),
            ),
        ]),
      );

  Widget _stat(String value, String label) => _card(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(value, style: AppTypography.h2),
          const SizedBox(height: 2),
          Text(label, style: AppTypography.captionS, maxLines: 2),
        ]),
      );

  Widget _tickets(PromoMe m) => _card(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (!m.isLeaderboard) ...[
            Text('promo.my_tickets'.tr(), style: AppTypography.bodyMMedium),
            const SizedBox(height: 10),
          ],
          Wrap(spacing: 8, runSpacing: 8, children: [
            for (final t in m.isLeaderboard ? const <String>[] : m.tickets)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(color: AppPalette.accentSubtle, borderRadius: BorderRadius.circular(8)),
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  const HIcon(Icons.confirmation_number_outlined, size: 16),
                  const SizedBox(width: 4),
                  Text(t, style: AppTypography.captionSemibold),
                ]),
              ),
          ]),
          if (m.ticketsWaiting > 0) ...[
            const SizedBox(height: 8),
            Text((m.isLeaderboard ? 'promo.points_waiting' : 'promo.tickets_waiting').tr(args: ['${m.ticketsWaiting}']), style: AppTypography.captionS),
          ],
        ]),
      );

  Widget _prizes(PromoCampaign c) => GridView.count(
        crossAxisCount: 2,
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        childAspectRatio: 0.95,
        children: [
          for (final p in c.prizes)
            _card(
              padding: const EdgeInsets.all(10),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Expanded(
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: Container(
                      width: double.infinity,
                      color: AppPalette.brandSubtle,
                      child: (p.imageUrl ?? '').isEmpty
                          ? const HIcon(Icons.card_giftcard_rounded, size: 40, color: AppPalette.brand)
                          : Image.network(AppConfig.mediaUrl(p.imageUrl), fit: BoxFit.cover,
                              errorBuilder: (_, __, ___) =>
                                  const HIcon(Icons.card_giftcard_rounded, size: 40, color: AppPalette.brand)),
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                Text(p.title, style: AppTypography.bodyMMedium, maxLines: 2, overflow: TextOverflow.ellipsis),
                if (p.quantity > 1) Text('× ${p.quantity}', style: AppTypography.captionS),
              ]),
            ),
        ],
      );

  Widget _rules(PromoMe m) {
    final c = m.campaign;
    final cond = c?.condition ?? (m.isDriver ? 'docs_approved' : 'registered');
    final per = c?.ticketsPerReferral ?? 1;
    return _card(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('promo.how_title'.tr(), style: AppTypography.bodyMMedium),
        const SizedBox(height: 10),
        _step('1', (m.isDriver ? 'promo.how_1_driver' : 'promo.how_1_client').tr()),
        _step('2', 'promo.how_2_$cond'.tr()),
        _step('3', (m.isLeaderboard ? 'promo.how_3_leaderboard' : 'promo.how_3').tr(args: ['$per'])),
        _step('4', (m.isLeaderboard ? 'promo.how_4_leaderboard' : 'promo.how_4').tr()),
      ]),
    );
  }

  Widget _step(String n, String text) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          CircleAvatar(
            radius: 11,
            backgroundColor: AppPalette.brandSubtle,
            child: Text(n, style: AppTypography.captionSemibold.copyWith(color: AppPalette.textBrand)),
          ),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: AppTypography.body)),
        ]),
      );

  Widget _draw(PromoDraw d) {
    final key = d.isLeaderboard ? 'promo.draw_meta_leaderboard' : 'promo.draw_meta';
    return Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: _card(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(d.campaign, style: AppTypography.bodyMMedium),
            Text(key.tr(args: [DateFormat('dd.MM.yyyy').format(d.drawnAt), '${d.participants}']),
                style: AppTypography.captionS),
            const SizedBox(height: 8),
            for (final w in d.winners)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(children: [
                  SizedBox(width: 24, child: Text('${w.place}.', style: AppTypography.captionSemibold)),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${w.name} · ${w.phone}', style: AppTypography.body),
                      Text(
                          d.isLeaderboard && w.points != null
                              ? '${w.prize} · ${'promo.points_short'.tr(args: ['${w.points}'])}'
                              : '${w.prize} · ${w.ticket}',
                          style: AppTypography.captionS),
                    ]),
                  ),
                ]),
              ),
          ]),
        ),
      );
  }
}

/// Profildagi banner — ekranga kirish (mijoz va haydovchi profillari).
class PromoBanner extends StatelessWidget {
  const PromoBanner({super.key, required this.isDriver, required this.onTap});

  final bool isDriver;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Material(
        color: Colors.transparent,
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: Ink(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              gradient: const LinearGradient(colors: [Color(0xFF316DC8), Color(0xFF1E4C9A)]),
            ),
            child: Row(children: [
              const HIcon(Icons.card_giftcard_rounded, color: Colors.white, size: 30),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  (isDriver ? 'promo.headline_driver' : 'promo.headline_client').tr(),
                  style: AppTypography.bodyMMedium.copyWith(color: Colors.white),
                ),
              ),
              const HIcon(Icons.chevron_right_rounded, color: Colors.white),
            ]),
          ),
        ),
      );
}
