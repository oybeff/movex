import 'dart:async';

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/constants/app_config.dart';
import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';
import '../data/go_api.dart';
import 'go_widgets.dart';

const _categories = ['all', 'free', 'fuel', 'paynet', 'clothes', 'priority', 'other'];
const _categoryIcons = <String, IconData>{
  'free': Icons.local_offer_outlined,
  'fuel': Icons.local_shipping_rounded,
  'paynet': Icons.phone_rounded,
  'clothes': Icons.shopping_cart_rounded,
  'priority': Icons.bolt_rounded,
  'other': Icons.card_giftcard_rounded,
};

Widget _image(String? url, String category, {double iconSize = 44}) {
  final empty = Center(
    child: HIcon(_categoryIcons[category] ?? Icons.card_giftcard_rounded, size: iconSize, color: GoColors.goldDark),
  );
  return ColoredBox(
    color: GoColors.waitBg,
    child: url == null || url.isEmpty
        ? empty
        : Image.network(AppConfig.mediaUrl(url), fit: BoxFit.cover, errorBuilder: (_, _, _) => empty),
  );
}

class GoGiftsPage extends StatefulWidget {
  const GoGiftsPage({super.key});

  @override
  State<GoGiftsPage> createState() => _GoGiftsPageState();
}

class _GoGiftsPageState extends State<GoGiftsPage> {
  final _api = GoApi();
  GoSummary? _s;
  List<GoGift>? _gifts;
  Object? _error;
  String _cat = 'all';
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _load();
    // Panelda qo'shilgan sovg'a bir daqiqa ichida o'zi chiqsin (ТЗ)
    _timer = Timer.periodic(const Duration(seconds: 40), (_) => _load());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final r = await Future.wait<Object>([_api.summary(), _api.gifts()]);
      if (mounted)
        setState(() {
          _s = r[0] as GoSummary;
          _gifts = r[1] as List<GoGift>;
          _error = null;
        });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) => GoScaffold<List<GoGift>>(
    title: 'go.shop'.tr(),
    data: _gifts,
    error: _error,
    onRefresh: _load,
    action: IconButton(
      tooltip: 'go.my_gifts'.tr(),
      onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const GoMyGiftsPage())),
      icon: const HIcon(Icons.receipt_long_rounded, color: Colors.white),
    ),
    header: _s == null
        ? null
        : Row(
            children: [
              const GoCoin(size: 32),
              const SizedBox(width: 10),
              Text('${_s!.balance} Go', style: AppTypography.h2.copyWith(color: Colors.white)),
            ],
          ),
    builder: (all) {
      final have = {for (final g in all) g.category};
      final list = [
        for (final g in all)
          if (_cat == 'all' || g.category == _cat) g,
      ];
      return [
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (final c in _categories)
                if (c == 'all' || have.contains(c))
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text('go.cat_$c'.tr()),
                      selected: _cat == c,
                      onSelected: (_) => setState(() => _cat = c),
                    ),
                  ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (list.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 60),
            child: Text('go.no_gifts'.tr(), textAlign: TextAlign.center, style: AppTypography.subtitle),
          ),
        for (var i = 0; i < list.length; i += 2)
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(child: _card(list[i])),
                const SizedBox(width: 10),
                Expanded(child: i + 1 < list.length ? _card(list[i + 1]) : const SizedBox()),
              ],
            ),
          ),
      ];
    },
  );

  Widget _card(GoGift g) => GoCard(
    padding: EdgeInsets.zero,
    onTap: () => _open(g),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AspectRatio(aspectRatio: 1.35, child: _image(g.imageUrl, g.category)),
        Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(g.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: AppTypography.bodyMMedium),
              const SizedBox(height: 6),
              Row(
                children: [
                  const GoCoin(size: 20),
                  const SizedBox(width: 6),
                  Flexible(child: Text('${g.price} Go', style: AppTypography.h3)),
                ],
              ),
              const SizedBox(height: 6),
              _state(g),
            ],
          ),
        ),
      ],
    ),
  );

  Widget _state(GoGift g) {
    final balance = _s?.balance ?? 0;
    if (g.soldOut) return GoChip.bad('go.sold_out'.tr());
    if (g.limitReached) return GoChip.muted('go.limit_reached'.tr());
    if (balance < g.price) return GoChip.wait('go.need_more'.tr(args: ['${g.price - balance}']));
    if (g.stock != null) return GoChip('go.left'.tr(args: ['${g.stock}']));
    return GoChip('go.can_take'.tr());
  }

  Future<void> _open(GoGift g) async {
    final r = await showGoSheet<GoRedemption>(
      context,
      (_) => _GiftSheet(api: _api, gift: g, balance: _s?.balance ?? 0),
    );
    if (!mounted) return;
    unawaited(_load());
    if (r == null) return;
    await showGoSheet<void>(
      context,
      (c) => Column(
        children: [
          const GoCoin(size: 72),
          const SizedBox(height: 14),
          Text(
            (r.status == 'done' ? 'go.taken_title' : 'go.request_title').tr(),
            style: AppTypography.h2,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 8),
          Text(
            (r.status == 'done' ? 'go.taken_text' : 'go.request_text').tr(args: [r.title]),
            style: AppTypography.subtitle,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 20),
          GoButton('go.ok'.tr(), onPressed: () => Navigator.of(c).pop()),
        ],
      ),
    );
  }
}

class _GiftSheet extends StatefulWidget {
  const _GiftSheet({required this.api, required this.gift, required this.balance});
  final GoApi api;
  final GoGift gift;
  final int balance;

  @override
  State<_GiftSheet> createState() => _GiftSheetState();
}

class _GiftSheetState extends State<_GiftSheet> {
  final _key = GoApi.newKey();
  bool _busy = false;
  String? _error;

  Future<void> _take() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await widget.api.redeem(widget.gift.id, _key);
      if (mounted) Navigator.of(context).pop(r);
    } catch (e) {
      if (mounted)
        setState(() {
          _busy = false;
          _error = getErrorMessage(e);
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final g = widget.gift;
    final short = g.price - widget.balance;
    final off = g.soldOut || g.limitReached || short > 0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(20),
          child: AspectRatio(aspectRatio: 1.9, child: _image(g.imageUrl, g.category, iconSize: 72)),
        ),
        const SizedBox(height: 14),
        Text(g.title, style: AppTypography.h2),
        if (g.description.isNotEmpty) ...[const SizedBox(height: 6), Text(g.description, style: AppTypography.bodyM)],
        const SizedBox(height: 10),
        Text((g.auto ? 'go.auto_hint' : 'go.manual_hint').tr(), style: AppTypography.captionS),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(_error!, style: AppTypography.bodyM.copyWith(color: AppPalette.textDanger)),
          ),
        const SizedBox(height: 16),
        GoButton(
          g.soldOut
              ? 'go.sold_out'.tr()
              : g.limitReached
              ? 'go.limit_reached'.tr()
              : short > 0
              ? 'go.need_more'.tr(args: ['$short'])
              : 'go.take'.tr(args: ['${g.price}']),
          busy: _busy,
          color: GoColors.gold,
          dark: true,
          onPressed: off ? null : _take,
        ),
      ],
    );
  }
}

class GoMyGiftsPage extends StatefulWidget {
  const GoMyGiftsPage({super.key});

  @override
  State<GoMyGiftsPage> createState() => _GoMyGiftsPageState();
}

class _GoMyGiftsPageState extends State<GoMyGiftsPage> {
  List<GoRedemption>? _list;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final l = await GoApi().myGifts();
      if (mounted)
        setState(() {
          _list = l;
          _error = null;
        });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) => GoScaffold<List<GoRedemption>>(
    title: 'go.my_gifts'.tr(),
    data: _list,
    error: _error,
    onRefresh: _load,
    builder: (l) => [
      if (l.isEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 60),
          child: Text('go.my_gifts_empty'.tr(), textAlign: TextAlign.center, style: AppTypography.subtitle),
        ),
      for (final r in l)
        GoCard(
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: SizedBox(width: 56, height: 56, child: _image(r.imageUrl, 'other', iconSize: 26)),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(r.title, style: AppTypography.bodyMMedium),
                    Text(
                      '${r.price} Go${r.createdAt == null ? '' : ' · ${DateFormat('dd.MM.yyyy HH:mm').format(r.createdAt!)}'}',
                      style: AppTypography.captionS,
                    ),
                    if (r.status == 'rejected' && r.rejectReason != null)
                      Text(r.rejectReason!, style: AppTypography.captionS.copyWith(color: AppPalette.textDanger)),
                    if (r.status == 'done' && r.note != null) Text(r.note!, style: AppTypography.captionS),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              switch (r.status) {
                'done' => GoChip('go.st_done'.tr()),
                'rejected' => GoChip.bad('go.st_rejected'.tr()),
                _ => GoChip.wait('go.st_new'.tr()),
              },
            ],
          ),
        ),
    ],
  );
}
