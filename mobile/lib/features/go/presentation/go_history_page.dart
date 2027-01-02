import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../data/go_api.dart';
import 'go_widgets.dart';

class GoHistoryPage extends StatefulWidget {
  const GoHistoryPage({super.key});

  @override
  State<GoHistoryPage> createState() => _GoHistoryPageState();
}

class _GoHistoryPageState extends State<GoHistoryPage> {
  static const _page = 100;
  final _api = GoApi();
  List<GoEntry>? _list;
  Object? _error;
  bool _more = false, _busy = false;
  String _tab = 'all';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final l = await _api.history();
      if (mounted)
        setState(() {
          _list = l;
          _error = null;
          _more = l.length >= _page;
        });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _next() async {
    setState(() => _busy = true);
    try {
      final l = await _api.history(before: _list!.last.id);
      if (mounted)
        setState(() {
          _list = [..._list!, ...l];
          _more = l.length >= _page;
        });
    } catch (e) {
      if (mounted) goSnack(context, getErrorMessage(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  static bool _in(String tab, GoEntry e) => switch (tab) {
    'tg' => const {'invite_tg', 'tg_join', 'tg_share'}.contains(e.reason),
    'sms' => e.reason == 'invite_sms',
    _ => true,
  };

  @override
  Widget build(BuildContext context) => GoScaffold<List<GoEntry>>(
    title: 'go.history'.tr(),
    data: _list,
    error: _error,
    onRefresh: _load,
    builder: (all) {
      final l = [
        for (final e in all)
          if (_in(_tab, e)) e,
      ];
      return [
        Wrap(
          spacing: 8,
          children: [
            for (final t in const ['all', 'tg', 'sms'])
              ChoiceChip(
                label: Text('go.tab_$t'.tr()),
                selected: _tab == t,
                onSelected: (_) => setState(() => _tab = t),
              ),
          ],
        ),
        const SizedBox(height: 12),
        if (l.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 60),
            child: Text('go.history_empty'.tr(), textAlign: TextAlign.center, style: AppTypography.subtitle),
          ),
        for (final e in l)
          GoCard(
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        e.reason == 'refund' ? 'go.refund'.tr(args: [e.title]) : e.title,
                        style: AppTypography.bodyMMedium,
                      ),
                      Text(
                        [
                          if ((e.who ?? '').isNotEmpty) e.who!,
                          if (e.createdAt != null) DateFormat('dd.MM.yyyy HH:mm').format(e.createdAt!),
                        ].join(' · '),
                        style: AppTypography.captionS,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                Text(
                  '${e.amount > 0 ? '+' : '−'}${e.amount.abs()} Go',
                  style: AppTypography.bodyMMedium.copyWith(color: e.amount > 0 ? GoColors.ok : AppPalette.textDanger),
                ),
              ],
            ),
          ),
        if (_more)
          Center(
            child: TextButton(onPressed: _busy ? null : _next, child: Text('go.more'.tr())),
          ),
      ];
    },
  );
}
