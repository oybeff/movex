import 'dart:async';

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/utils/error_handler.dart';
import '../../../core/widgets/h_icon.dart';
import '../data/go_api.dart';
import 'go_invite.dart';
import 'go_widgets.dart';

class GoTasksPage extends StatefulWidget {
  const GoTasksPage({super.key, required this.summary});
  final GoSummary summary;

  @override
  State<GoTasksPage> createState() => _GoTasksPageState();
}

class _GoTasksPageState extends State<GoTasksPage> {
  final _api = GoApi();
  late GoSummary _s = widget.summary;
  List<GoTask>? _tasks;
  Object? _error;
  String? _busy;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      // Avval balans: server o'sha paytda yangi Go'larni hisoblaydi
      final s = await _api.summary();
      final t = await _api.tasks();
      if (mounted)
        setState(() {
          _s = s;
          _tasks = t;
          _error = null;
        });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  Future<void> _complete(GoTask t, {XFile? photo}) async {
    if (_busy != null) return;
    setState(() => _busy = t.code);
    try {
      final r = await _api.complete(t.code, photo: photo);
      if (!mounted) return;
      if (r.done) goSnack(context, 'go.got'.tr(args: ['${t.amount}']));
      if (r.state == 'pending') goSnack(context, 'go.photo_sent'.tr());
      await _load();
    } catch (e) {
      if (mounted) goSnack(context, getErrorMessage(e));
    } finally {
      if (mounted) setState(() => _busy = null);
    }
  }

  Future<void> _tap(GoTask t) async {
    if (t.done || t.state == 'pending') return;
    switch (t.code) {
      case 'invite_sms':
        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => GoSmsPage(summary: _s)));
        if (mounted) unawaited(_load());
      case 'invite_tg':
        await inviteByTelegram(context, _s);
      case 'tg_join':
        await showGoSheet<void>(context, (_) => _TelegramJoin(api: _api, task: t, linked: _s.tgLinked));
        if (mounted) unawaited(_load());
      case 'tg_share' || 'ig_follow':
        if (t.url != null) await openGoUrl(context, t.url!);
        if (mounted) await _complete(t);
      case 'sticker':
        await _sticker(t);
      default:
        // Server o'zi ko'radi: bosish bilan olinmaydi
        goSnack(context, t.subtitle);
    }
  }

  Future<void> _sticker(GoTask t) async {
    final src = await showGoSheet<ImageSource>(
      context,
      (c) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(t.title, style: AppTypography.h3),
          const SizedBox(height: 6),
          Text('go.sticker_hint'.tr(), style: AppTypography.subtitle),
          const SizedBox(height: 16),
          GoButton('go.camera'.tr(), onPressed: () => Navigator.of(c).pop(ImageSource.camera)),
          const SizedBox(height: 8),
          TextButton(onPressed: () => Navigator.of(c).pop(ImageSource.gallery), child: Text('go.gallery'.tr())),
        ],
      ),
    );
    if (src == null) return;
    try {
      final f = await ImagePicker().pickImage(source: src, maxWidth: 1600, imageQuality: 82);
      if (f != null && mounted) await _complete(t, photo: f);
    } catch (e) {
      if (mounted) goSnack(context, getErrorMessage(e));
    }
  }

  static const _icons = <String, (IconData, Color)>{
    'invite_sms': (Icons.sms_rounded, AppPalette.brand),
    'invite_tg': (Icons.telegram, GoColors.telegram),
    'tg_join': (Icons.telegram, GoColors.telegram),
    'tg_share': (Icons.send_rounded, GoColors.telegram),
    'ig_follow': (Icons.photo_camera_outlined, GoColors.instagram),
    'profile_full': (Icons.badge_outlined, AppPalette.brand),
    'first_order': (Icons.local_shipping_rounded, GoColors.ok),
    'online_7days': (Icons.calendar_month_rounded, GoColors.wait),
    'sticker': (Icons.add_a_photo_outlined, GoColors.instagram),
    'invite_first_order': (Icons.person_add, GoColors.ok),
  };

  @override
  Widget build(BuildContext context) => GoScaffold<List<GoTask>>(
    title: 'go.tasks'.tr(),
    data: _tasks,
    error: _error,
    onRefresh: _load,
    header: Row(
      children: [
        const GoCoin(size: 32),
        const SizedBox(width: 10),
        Text('${_s.balance} Go', style: AppTypography.h2.copyWith(color: Colors.white)),
      ],
    ),
    builder: (list) => [for (final t in list) _item(t)],
  );

  Widget _item(GoTask t) {
    final (icon, color) = _icons[t.code] ?? (Icons.star_rounded, AppPalette.brand);
    final goal = t.goal;
    return GoCard(
      onTap: t.done || t.state == 'pending' || _busy != null ? null : () => _tap(t),
      child: Row(
        children: [
          GoRoundIcon(icon, color: t.done ? AppPalette.iconSecondary : color),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(t.title, style: AppTypography.bodyMMedium),
                if (t.subtitle.isNotEmpty) Text(t.subtitle, style: AppTypography.captionS),
                if (t.limitType == 'day') Text('go.per_day'.tr(args: ['${t.limit}']), style: AppTypography.captionS),
                if (t.rejectReason != null)
                  Text(
                    'go.rejected_why'.tr(args: [t.rejectReason!]),
                    style: AppTypography.captionS.copyWith(color: AppPalette.textDanger),
                  ),
                if (goal != null) ...[
                  const SizedBox(height: 6),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: (t.progress ?? 0) / goal,
                      minHeight: 6,
                      backgroundColor: GoColors.page,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text('${t.progress ?? 0} / $goal', style: AppTypography.captionS),
                ],
              ],
            ),
          ),
          const SizedBox(width: 10),
          if (_busy == t.code)
            const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
          else if (t.done)
            const HIcon(Icons.check_circle_rounded, color: GoColors.ok)
          else if (t.state == 'pending')
            GoChip.wait('go.checking'.tr())
          else
            GoChip('+${t.amount} Go'),
        ],
      ),
    );
  }
}

/// Kanalga a'zolikni bot tekshiradi: avval Telegram ulanadi (bot → Start).
class _TelegramJoin extends StatefulWidget {
  const _TelegramJoin({required this.api, required this.task, required this.linked});
  final GoApi api;
  final GoTask task;
  final bool linked;

  @override
  State<_TelegramJoin> createState() => _TelegramJoinState();
}

class _TelegramJoinState extends State<_TelegramJoin> with WidgetsBindingObserver {
  late bool _linked = widget.linked;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  /// Botdan qaytdi — ulandimi, serverdan so'raymiz.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed || _linked) return;
    widget.api
        .summary()
        .then((s) {
          if (mounted) setState(() => _linked = s.tgLinked);
        })
        .catchError((_) {});
  }

  Future<void> _run(Future<void> Function() f) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await f();
    } catch (e) {
      if (mounted) setState(() => _error = getErrorMessage(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _link() => _run(() async {
    final url = await widget.api.telegramLink();
    if (!mounted) return;
    if (url == null) {
      setState(() => _linked = true);
    } else {
      await openGoUrl(context, url);
    }
  });

  Future<void> _check() => _run(() async {
    final t = await widget.api.complete(widget.task.code);
    if (!mounted || !t.done) return;
    goSnack(context, 'go.got'.tr(args: ['${t.amount}']));
    Navigator.of(context).pop();
  });

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(widget.task.title, style: AppTypography.h3),
      const SizedBox(height: 8),
      GoStep(
        1,
        'go.join_step1'.tr(),
        done: _linked,
        trailing: _linked ? null : TextButton(onPressed: _busy ? null : _link, child: Text('go.link'.tr())),
      ),
      GoStep(
        2,
        'go.join_step2'.tr(args: [widget.task.subtitle]),
        trailing: TextButton(
          onPressed: () => openGoUrl(context, widget.task.url ?? 'https://t.me/movexgo_uz'),
          child: Text('go.open'.tr()),
        ),
      ),
      GoStep(3, 'go.join_step3'.tr()),
      if (_error != null)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(_error!, style: AppTypography.bodyM.copyWith(color: AppPalette.textDanger)),
        ),
      const SizedBox(height: 14),
      GoButton(
        'go.check'.tr(args: ['${widget.task.amount}']),
        color: GoColors.telegram,
        busy: _busy,
        onPressed: _linked ? _check : null,
      ),
    ],
  );
}
