import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/theme/app_tokens.dart';
import '../data/go_api.dart';
import 'go_page.dart';
import 'go_widgets.dart';

/// Oylik reyting (faqat haydovchilar): top-10, mening o'rnim, hududlar.
class GoRatingPage extends StatefulWidget {
  const GoRatingPage({super.key, required this.summary});
  final GoSummary summary;

  @override
  State<GoRatingPage> createState() => _GoRatingPageState();
}

class _GoRatingPageState extends State<GoRatingPage> {
  final _api = GoApi();
  late GoSummary _s = widget.summary;
  GoBoard? _b;
  Object? _error;
  bool _last = false, _regions = false;
  int _req = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final n = ++_req;
    try {
      final b = await _api.leaderboard(last: _last);
      if (mounted && n == _req)
        setState(() {
          _b = b;
          _error = null;
        });
    } catch (e) {
      if (mounted && n == _req) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) => GoScaffold<GoBoard>(
    title: 'go.rating'.tr(),
    data: _b,
    error: _error,
    onRefresh: _load,
    header: Wrap(
      spacing: 8,
      children: [
        for (final v in const [false, true])
          ChoiceChip(
            label: Text((v ? 'go.last_month' : 'go.this_month').tr()),
            selected: _last == v,
            onSelected: (_) {
              setState(() {
                _last = v;
                _b = null;
              });
              _load();
            },
          ),
      ],
    ),
    builder: (b) {
      final list = _regions ? b.regions : b.top;
      return [
        SegmentedButton<bool>(
          showSelectedIcon: false,
          segments: [
            ButtonSegment(value: false, label: Text('go.tab_drivers'.tr())),
            ButtonSegment(value: true, label: Text('go.tab_regions'.tr())),
          ],
          selected: {_regions},
          onSelectionChanged: (v) => setState(() => _regions = v.first),
        ),
        const SizedBox(height: 12),
        if (!_regions && b.hasMe) _me(b),
        if (_regions) _myRegion(),
        if (list.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 50),
            child: Text('go.rating_empty'.tr(), textAlign: TextAlign.center, style: AppTypography.subtitle),
          ),
        if (list.length >= 3) _podium(list),
        for (final r in list.length >= 3 ? list.skip(3) : list) _row(r),
        const SizedBox(height: 8),
        Text(
          _regions ? 'go.regions_rule'.tr() : 'go.rating_rule'.tr(args: ['${_s.pointsPerOrder}']),
          style: AppTypography.captionS,
        ),
      ];
    },
  );

  Widget _me(GoBoard b) => GoCard(
    color: AppPalette.brandSubtle,
    child: Row(
      children: [
        Text(b.myPlace == null ? '—' : '${b.myPlace}', style: AppTypography.h2.copyWith(color: AppPalette.textBrand)),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('go.my_place'.tr(), style: AppTypography.bodyMMedium),
              Text(
                b.toTop10 > 0 ? 'go.to_top10'.tr(args: ['${b.toTop10}']) : 'go.in_top10'.tr(),
                style: AppTypography.captionS,
              ),
            ],
          ),
        ),
        Text('go.points'.tr(args: ['${b.myScore}']), style: AppTypography.bodyMMedium),
      ],
    ),
  );

  Widget _myRegion() => GoCard(
    color: AppPalette.brandSubtle,
    onTap: () => pickGoRegion(context, _api, _s, () async {
      final s = await _api.summary();
      if (mounted) setState(() => _s = s);
      await _load();
    }),
    child: Row(
      children: [
        const GoRoundIcon(Icons.location_on_rounded, size: 36),
        const SizedBox(width: 12),
        Expanded(child: Text(_s.region ?? 'go.region_ask'.tr(), style: AppTypography.bodyMMedium)),
        Text('go.change'.tr(), style: AppTypography.captionS.copyWith(color: AppPalette.textBrand)),
      ],
    ),
  );

  Widget _podium(List<GoLeader> l) {
    Widget col(GoLeader r, double h) => Expanded(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          Text(
            r.name,
            maxLines: 2,
            textAlign: TextAlign.center,
            overflow: TextOverflow.ellipsis,
            style: AppTypography.captionS.copyWith(
              fontWeight: FontWeight.w700,
              color: r.me ? AppPalette.textBrand : AppPalette.textPrimary,
            ),
          ),
          const SizedBox(height: 6),
          Container(
            height: h,
            margin: const EdgeInsets.symmetric(horizontal: 4),
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: r.place == 1 ? GoColors.gold : AppPalette.surface,
              borderRadius: const BorderRadius.vertical(top: Radius.circular(18)),
            ),
            child: FittedBox(
              child: Padding(
                padding: const EdgeInsets.all(8),
                child: Column(
                  children: [
                    Text('${r.place}', style: AppTypography.h1),
                    Text('${r.score}', style: AppTypography.bodyMMedium),
                    if (r.prize != null) Text(r.prize!, style: AppTypography.captionS),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: SizedBox(
        height: 190,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [col(l[1], 96), col(l[0], 128), col(l[2], 80)],
        ),
      ),
    );
  }

  Widget _row(GoLeader r) => GoCard(
    color: r.me ? AppPalette.brandSubtle : null,
    child: Row(
      children: [
        SizedBox(width: 30, child: Text('${r.place}', style: AppTypography.h3)),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(r.name, style: AppTypography.bodyMMedium),
              if (r.prize != null) Text(r.prize!, style: AppTypography.captionS.copyWith(color: GoColors.ok)),
            ],
          ),
        ),
        Text('${r.score}', style: AppTypography.bodyMMedium),
      ],
    ),
  );
}
