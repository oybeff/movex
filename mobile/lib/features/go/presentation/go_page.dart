import 'dart:async';

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';
import '../data/go_api.dart';
import 'go_gifts_page.dart';
import 'go_history_page.dart';
import 'go_invite.dart';
import 'go_rating_page.dart';
import 'go_tasks_page.dart';
import 'go_widgets.dart';

/// Go bonus — asosiy ekran: balans, taklif, do'kon, vazifalar, reyting.
class GoPage extends StatefulWidget {
  const GoPage({super.key});

  @override
  State<GoPage> createState() => _GoPageState();
}

class _GoPageState extends State<GoPage> with WidgetsBindingObserver {
  final _api = GoApi();
  GoSummary? _s;
  Object? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Telegram yoki SMS'dan qaytdi — balans o'zgargan bo'lishi mumkin.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _load();
  }

  Future<void> _load() async {
    try {
      final s = await _api.summary();
      if (mounted)
        setState(() {
          _s = s;
          _error = null;
        });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _push(Widget page) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    if (mounted) unawaited(_load());
  }

  @override
  Widget build(BuildContext context) {
    final s = _s;
    return GoScaffold<GoSummary>(
      title: 'go.title'.tr(),
      data: s,
      error: _error,
      onRefresh: _load,
      action: IconButton(
        tooltip: 'go.history'.tr(),
        onPressed: () => _push(const GoHistoryPage()),
        icon: const HIcon(Icons.history_rounded, color: Colors.white),
      ),
      header: s == null ? null : _balance(s),
      builder: (s) => s.enabled ? _body(s) : [GoCard(child: Text('go.disabled'.tr(), style: AppTypography.bodyM))],
    );
  }

  Widget _balance(GoSummary s) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text('go.balance'.tr(), style: AppTypography.bodyM.copyWith(color: Colors.white70)),
      const SizedBox(height: 4),
      Row(
        children: [
          const GoCoin(size: 44),
          const SizedBox(width: 12),
          Flexible(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text('${s.balance} Go', style: AppTypography.display.copyWith(color: Colors.white)),
            ),
          ),
        ],
      ),
      const SizedBox(height: 6),
      Text(
        [
          'go.month_earned'.tr(args: ['${s.monthEarned}']),
          if (s.isDriver && s.dayPrice > 0) 'go.rate'.tr(args: ['${s.dayPrice}']),
        ].join('  ·  '),
        style: AppTypography.captionS.copyWith(color: GoColors.gold),
      ),
    ],
  );

  List<Widget> _body(GoSummary s) {
    final sms = s.amounts['invite_sms'], tg = s.amounts['invite_tg'];
    return [
      for (final (at, key) in [(s.commissionFreeUntil, 'go.perk_commission'), (s.priorityUntil, 'go.perk_priority')])
        if (at != null)
          GoCard(
            color: GoColors.okBg,
            child: Row(
              children: [
                const HIcon(Icons.check_circle_rounded, color: GoColors.ok),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    key.tr(args: [DateFormat('dd.MM HH:mm').format(at)]),
                    style: AppTypography.bodyMMedium.copyWith(color: GoColors.ok),
                  ),
                ),
              ],
            ),
          ),
      if (s.isDriver && s.region == null && s.regions.isNotEmpty)
        _row(
          Icons.location_on_rounded,
          'go.region_ask'.tr(),
          'go.region_hint'.tr(),
          () => pickGoRegion(context, _api, s, _load),
        ),
      if (sms != null || tg != null)
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (sms != null)
                Expanded(
                  child: _tile(
                    Icons.sms_rounded,
                    'go.tile_sms'.tr(),
                    sms,
                    AppPalette.brand,
                    () => _push(GoSmsPage(summary: s)),
                  ),
                ),
              if (sms != null && tg != null) const SizedBox(width: 10),
              if (tg != null)
                Expanded(
                  child: _tile(Icons.telegram, 'go.tile_tg'.tr(), tg, GoColors.telegram, () async {
                    await inviteByTelegram(context, s);
                  }),
                ),
            ],
          ),
        ),
      GoCard(
        color: GoColors.gold,
        onTap: () => _push(const GoGiftsPage()),
        child: Row(
          children: [
            const HIcon(Icons.card_giftcard_rounded, color: GoColors.navy, size: 34),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('go.shop'.tr(), style: AppTypography.h3),
                  Text((s.isDriver ? 'go.shop_hint_driver' : 'go.shop_hint').tr(), style: AppTypography.bodyM),
                ],
              ),
            ),
            const HIcon(Icons.chevron_right_rounded, color: GoColors.navy),
          ],
        ),
      ),
      _row(Icons.assignment_turned_in, 'go.tasks'.tr(), 'go.tasks_hint'.tr(), () => _push(GoTasksPage(summary: s))),
      if (s.isDriver)
        _row(
          Icons.emoji_events_rounded,
          'go.rating'.tr(),
          'go.rating_hint'.tr(),
          () => _push(GoRatingPage(summary: s)),
        ),
      _row(Icons.receipt_long_rounded, 'go.my_gifts'.tr(), 'go.my_gifts_hint'.tr(), () => _push(const GoMyGiftsPage())),
      if (tg != null || sms != null) GoPreview(text: goInviteText(s, tg != null ? s.linkTg : s.linkSms)),
    ];
  }

  Widget _tile(IconData icon, String title, int amount, Color color, VoidCallback onTap) => GoCard(
    onTap: onTap,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        GoRoundIcon(icon, color: color),
        const SizedBox(height: 10),
        Text(title, style: AppTypography.bodyMMedium),
        const SizedBox(height: 8),
        GoChip('+$amount Go'),
      ],
    ),
  );

  Widget _row(IconData icon, String title, String sub, VoidCallback onTap) => GoCard(
    onTap: onTap,
    child: Row(
      children: [
        GoRoundIcon(icon),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: AppTypography.bodyMMedium),
              Text(sub, style: AppTypography.captionS),
            ],
          ),
        ),
        const HIcon(Icons.chevron_right_rounded, color: AppPalette.iconSecondary),
      ],
    ),
  );
}

/// Haydovchi hududi: «Hududlar» reytingi shu bo'yicha sanaladi.
Future<void> pickGoRegion(BuildContext context, GoApi api, GoSummary s, Future<void> Function() done) async {
  final r = await showGoSheet<String>(
    context,
    (c) => Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('go.region_ask'.tr(), style: AppTypography.h3),
        const SizedBox(height: 12),
        Wrap(
          spacing: 8,
          runSpacing: 4,
          children: [
            for (final x in s.regions)
              ChoiceChip(label: Text(x), selected: x == s.region, onSelected: (_) => Navigator.of(c).pop(x)),
          ],
        ),
      ],
    ),
  );
  if (r == null) return;
  try {
    await api.setRegion(r);
    await done();
  } catch (e) {
    if (context.mounted) goSnack(context, getErrorMessage(e));
  }
}

/// Profildagi karta: balans va uchta tugma. Go o'chiq bo'lsa — ko'rinmaydi.
class GoProfileCard extends StatefulWidget {
  const GoProfileCard({super.key});

  @override
  State<GoProfileCard> createState() => _GoProfileCardState();
}

class _GoProfileCardState extends State<GoProfileCard> {
  GoSummary? _s;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final s = await GoApi().summary();
      if (mounted) setState(() => _s = s);
    } catch (_) {}
  }

  Future<void> _push(Widget page) async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    if (mounted) unawaited(_load());
  }

  @override
  Widget build(BuildContext context) {
    final s = _s;
    if (s == null || !s.enabled) return const SizedBox.shrink();
    Widget btn(IconData icon, String key, Widget page) => Expanded(
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: () => _push(page),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 2),
          child: Column(
            children: [
              HIcon(icon, color: GoColors.gold, size: 22),
              const SizedBox(height: 4),
              Text(
                key.tr(),
                textAlign: TextAlign.center,
                style: AppTypography.captionS.copyWith(color: Colors.white),
              ),
            ],
          ),
        ),
      ),
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Material(
        color: GoColors.navy,
        borderRadius: BorderRadius.circular(20),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => _push(const GoPage()),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
            child: Column(
              children: [
                Row(
                  children: [
                    const GoCoin(size: 38),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('go.balance'.tr(), style: AppTypography.captionS.copyWith(color: Colors.white70)),
                          Text('${s.balance} Go', style: AppTypography.h3.copyWith(color: Colors.white)),
                        ],
                      ),
                    ),
                    const HIcon(Icons.chevron_right_rounded, color: Colors.white70),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    btn(Icons.person_add, 'go.btn_invite', const GoPage()),
                    btn(Icons.assignment_turned_in, 'go.tasks', GoTasksPage(summary: s)),
                    btn(Icons.history_rounded, 'go.history', const GoHistoryPage()),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
