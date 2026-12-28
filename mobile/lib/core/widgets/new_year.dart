import 'dart:async';
import 'dart:math' as math;

import 'package:easy_localization/easy_localization.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../theme/app_tokens.dart';

/// Новогоднее оформление (Шерзодбек 26.12.2026: «yangi yilga nimadir qo'shish
/// kerak», снег и шапка Деда Мороза, макет «Yangi yil dizayni»).
///
/// Включается и гаснет по дате телефона: 15 декабря — 14 января. Отдельная
/// сборка, чтобы убрать снег, не нужна. Всё нарисовано кодом, без картинок,
/// и ничего не перехватывает нажатия.
class NewYear {
  NewYear._();

  /// Для тестов: подменить «сегодня».
  @visibleForTesting
  static DateTime Function() clock = DateTime.now;

  static bool activeOn(DateTime d) => (d.month == 12 && d.day >= 15) || (d.month == 1 && d.day <= 14);

  static bool get active => activeOn(clock());

  /// Год на плашке: в декабре — наступающий, в январе — уже текущий.
  static int yearOn(DateTime d) => d.month == 12 ? d.year + 1 : d.year;

  static int get year => yearOn(clock());
}

const _hatRed = Color(0xFFD9252A);
const _hatDark = Color(0xFFB0171C);
const _snowShade = Color(0xFFCFE0F2);
const _gold = Color(0xFFF6B93B);
const _green = Color(0xFF1E8449);

/// Общий «такт» анимации. Таймер, а не AnimationController: под снегом лежит
/// карта (platform view), и 60 кадров в секунду ради снежинок её бы тормозили.
/// Стоит, когда приложение свёрнуто, экран перекрыт другим или в системе
/// выключены анимации.
mixin _SlowTick<T extends StatefulWidget> on State<T> implements WidgetsBindingObserver {
  final ValueNotifier<double> time = ValueNotifier(0);
  Timer? _timer;
  bool _resumed = true;
  bool _allowed = true;

  Duration get step;

  void _sync() {
    if (_resumed && _allowed) {
      _timer ??= Timer.periodic(step, (_) => time.value += step.inMilliseconds / 1000);
    } else {
      _timer?.cancel();
      _timer = null;
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _allowed = TickerMode.valuesOf(context).enabled &&
        !MediaQuery.disableAnimationsOf(context) &&
        (ModalRoute.of(context)?.isCurrent ?? true);
    _sync();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _resumed = state == AppLifecycleState.resumed;
    _sync();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    time.dispose();
    super.dispose();
  }
}

/// Падающий снег на весь экран. Класть последним в Stack.
class Snowfall extends StatefulWidget {
  const Snowfall({super.key, this.count = 34});

  final int count;

  @override
  State<Snowfall> createState() => _SnowfallState();
}

class _SnowfallState extends State<Snowfall> with WidgetsBindingObserver, _SlowTick {
  @override
  Duration get step => const Duration(milliseconds: 50);

  late final List<_Flake> _flakes = [
    for (var i = 0, r = math.Random(2027); i < widget.count; i++) _Flake.random(r, star: i % 5 == 0),
  ];

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: ExcludeSemantics(
          child: RepaintBoundary(
            child: CustomPaint(size: Size.infinite, painter: _SnowPainter(_flakes, time)),
          ),
        ),
      );
}

class _Flake {
  _Flake(this.x, this.y, this.r, this.speed, this.sway, this.phase, this.star);

  factory _Flake.random(math.Random r, {required bool star}) => _Flake(
        r.nextDouble(),
        r.nextDouble(),
        star ? 5 + r.nextDouble() * 3 : 1.4 + r.nextDouble() * 2.2,
        18 + r.nextDouble() * 26,
        6 + r.nextDouble() * 12,
        r.nextDouble() * math.pi * 2,
        star,
      );

  /// Доли экрана; скорость и качание — dp.
  final double x, y, r, speed, sway, phase;
  final bool star;
}

class _SnowPainter extends CustomPainter {
  _SnowPainter(this.flakes, this.time) : super(repaint: time);

  final List<_Flake> flakes;
  final ValueListenable<double> time;

  @override
  void paint(Canvas canvas, Size size) {
    final t = time.value;
    final fill = Paint()..color = const Color(0xE6FFFFFF);
    // Белая снежинка на белой шторке не видна — даём голубой ободок
    final rim = Paint()
      ..color = const Color(0x668FB8E0)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 0.8;
    final star = Paint()
      ..color = const Color(0x998FB8E0)
      ..strokeWidth = 1.1
      ..strokeCap = StrokeCap.round;
    final h = size.height + 24;
    for (final f in flakes) {
      final y = (f.y * h + t * f.speed) % h - 12;
      final x = f.x * size.width + math.sin(t * 0.8 + f.phase) * f.sway;
      final c = Offset(x, y);
      if (!f.star) {
        canvas.drawCircle(c, f.r, fill);
        canvas.drawCircle(c, f.r, rim);
        continue;
      }
      for (var k = 0; k < 3; k++) {
        final a = k * math.pi / 3 + t * 0.3 + f.phase;
        final d = Offset(math.cos(a), math.sin(a)) * f.r;
        canvas.drawLine(c - d, c + d, star);
        for (final s in const [-1, 1]) {
          final tip = c + d * (0.6 * s);
          for (final b in const [-0.6, 0.6]) {
            final dir = a + (s < 0 ? math.pi : 0) + b;
            canvas.drawLine(tip, tip + Offset(math.cos(dir), math.sin(dir)) * (f.r * .35), star);
          }
        }
      }
    }
  }

  @override
  bool shouldRepaint(_SnowPainter old) => old.flakes != flakes;
}

/// Гирлянда во всю ширину: провод с провисом, лампочки перемигиваются.
class Garland extends StatefulWidget {
  const Garland({super.key});

  @override
  State<Garland> createState() => _GarlandState();
}

class _GarlandState extends State<Garland> with WidgetsBindingObserver, _SlowTick {
  @override
  Duration get step => const Duration(milliseconds: 600);

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: ExcludeSemantics(
          child: RepaintBoundary(
            child: CustomPaint(size: const Size(double.infinity, 34), painter: _GarlandPainter(time)),
          ),
        ),
      );
}

class _GarlandPainter extends CustomPainter {
  _GarlandPainter(this.time) : super(repaint: time);

  final ValueListenable<double> time;

  static const _colors = [_gold, Color(0xFFE5484D), Color(0xFF3FB27F), Color(0xFF4A8BF5)];

  @override
  void paint(Canvas canvas, Size size) {
    double sag(double x) {
      final k = x / size.width * 2 - 1;
      return 3 + 15 * (1 - k * k);
    }

    final wire = Path()..moveTo(0, sag(0));
    for (var x = 8.0; x < size.width + 8; x += 8) {
      wire.lineTo(x, sag(x));
    }
    canvas.drawPath(
      wire,
      Paint()
        ..color = _green
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.8,
    );
    final tick = (time.value / 0.6).round();
    final n = math.max(6, (size.width / 30).round());
    for (var i = 0; i < n; i++) {
      final x = size.width * (i + .5) / n;
      final top = Offset(x, sag(x));
      final color = _colors[i % _colors.length];
      final lit = (i + tick) % 3 != 0;
      final bulb = top + const Offset(0, 8);
      if (lit) {
        canvas.drawCircle(bulb, 8, Paint()..color = color.withValues(alpha: .22));
      }
      canvas.drawRect(Rect.fromCenter(center: top + const Offset(0, 2), width: 4, height: 4), Paint()..color = _green);
      canvas.drawOval(
        Rect.fromCenter(center: bulb, width: 8, height: 10.5),
        Paint()..color = lit ? color : Color.lerp(color, Colors.white, .45)!,
      );
    }
  }

  @override
  bool shouldRepaint(_GarlandPainter old) => false;
}

/// Плашка «Yangi yil muborak! 2027».
class NewYearPill extends StatelessWidget {
  const NewYearPill({super.key});

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 9),
          decoration: BoxDecoration(
            color: const Color(0xFF14213D),
            borderRadius: BorderRadius.circular(AppRadius.full),
            boxShadow: AppShadows.card,
          ),
          child: FittedBox(
            fit: BoxFit.scaleDown,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const SantaHat(width: 22),
                const SizedBox(width: 8),
                Text('new_year.greeting'.tr(), style: _style),
                const SizedBox(width: 6),
                Text('${NewYear.year}', style: _style.copyWith(color: _gold)),
              ],
            ),
          ),
        ),
      );

  static const _style = TextStyle(
    fontFamily: 'Montserrat',
    fontSize: 14,
    height: 1.2,
    fontWeight: FontWeight.w800,
    color: Colors.white,
  );
}

/// Шапка Деда Мороза.
class SantaHat extends StatelessWidget {
  const SantaHat({super.key, required this.width});

  final double width;

  @override
  Widget build(BuildContext context) => CustomPaint(size: Size(width, width * .8), painter: const _HatPainter());
}

class _HatPainter extends CustomPainter {
  const _HatPainter();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 50, size.height / 40);
    final cone = Path()
      ..moveTo(6, 31)
      ..cubicTo(8, 14, 20, 2, 32, 4)
      ..cubicTo(40, 5, 45, 12, 45, 21)
      ..cubicTo(41, 16, 38, 15, 35, 16)
      ..cubicTo(38, 21, 39, 26, 39, 31)
      ..close();
    canvas.drawPath(cone, Paint()..color = _hatRed);
    canvas.drawPath(
      Path()
        ..moveTo(35, 16)
        ..cubicTo(31, 11, 27, 10, 23, 11)
        ..cubicTo(28, 12, 32, 15, 35, 20)
        ..close(),
      Paint()..color = _hatDark,
    );
    final white = Paint()..color = Colors.white;
    final edge = Paint()
      ..color = _snowShade
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.2;
    final brim = RRect.fromRectAndRadius(const Rect.fromLTWH(2, 28, 41, 10), const Radius.circular(5));
    canvas
      ..drawRRect(brim, white)
      ..drawRRect(brim, edge)
      ..drawCircle(const Offset(45, 23), 4.6, white)
      ..drawCircle(const Offset(45, 23), 4.6, edge);
  }

  @override
  bool shouldRepaint(_HatPainter old) => false;
}

/// Надевает шапку на правый верхний угол [child]; вне сезона — просто [child].
class HatOn extends StatelessWidget {
  const HatOn({super.key, required this.child, this.width = 24, this.top = -10, this.right = -5, this.left});

  final Widget child;
  final double width;
  final double top;
  final double right;

  /// Задан — шапка слева, [right] не учитывается.
  final double? left;

  @override
  Widget build(BuildContext context) {
    if (!NewYear.active) return child;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        child,
        Positioned(
          top: top,
          left: left,
          right: left == null ? right : null,
          child: IgnorePointer(
            child: Transform.rotate(angle: left == null ? .22 : -.22, child: SantaHat(width: width)),
          ),
        ),
      ],
    );
  }
}

/// Снежная шапка по верхней кромке карточки; вне сезона — просто [child].
class SnowCap extends StatelessWidget {
  const SnowCap({super.key, required this.child, this.inset = 8});

  final Widget child;

  /// Отступ от скруглённых углов.
  final double inset;

  @override
  Widget build(BuildContext context) {
    if (!NewYear.active) return child;
    return CustomPaint(foregroundPainter: _CapPainter(inset), child: child);
  }
}

class _CapPainter extends CustomPainter {
  const _CapPainter(this.inset);

  final double inset;

  static const _drops = [5.0, 3.0, 6.5, 4.0, 5.5, 3.0];

  @override
  void paint(Canvas canvas, Size size) {
    final l = inset * .5, r = size.width - inset * .5;
    final n = math.max(3, ((r - l) / 15).round());
    final w = (r - l) / n;
    final p = Path()..moveTo(l, 1);
    for (var i = 0; i < n; i++) {
      p.quadraticBezierTo(l + w * (i + .5), i.isEven ? -6 : -4.5, l + w * (i + 1), -1);
    }
    for (var i = n - 1; i >= 0; i--) {
      p.quadraticBezierTo(l + w * (i + .5), 1 + _drops[i % _drops.length] * 1.6, l + w * i, 1.5);
    }
    p.close();
    canvas
      ..drawPath(p, Paint()..color = Colors.white)
      ..drawPath(
        p,
        Paint()
          ..color = _snowShade
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1,
      );
  }

  @override
  bool shouldRepaint(_CapPainter old) => old.inset != inset;
}

/// Сугроб на верхней кромке шторки: ставится над [child], высоту не меняет.
class SnowDrift extends StatelessWidget {
  const SnowDrift({super.key, required this.child, this.left, this.right, this.enabled = true});

  final Widget child;

  /// Что стоит в сугробе: ёлка, подарки.
  final Widget? left;
  final Widget? right;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    // Структура дерева одна и та же в сезон и вне его: иначе шторка теряла
    // бы состояние при смене шага.
    final on = enabled && NewYear.active;
    return Stack(
      clipBehavior: Clip.none,
      children: [
        if (on)
          Positioned(
            top: -20,
            left: 0,
            right: 0,
            height: 44,
            child: IgnorePointer(
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  if (left != null) Positioned(left: 18, bottom: 37, child: left!),
                  if (right != null) Positioned(right: 18, bottom: 37, child: right!),
                  const Positioned.fill(child: CustomPaint(painter: _DriftPainter())),
                ],
              ),
            ),
          ),
        KeyedSubtree(key: const ValueKey('drift-child'), child: child),
      ],
    );
  }
}

class _DriftPainter extends CustomPainter {
  const _DriftPainter();

  @override
  void paint(Canvas canvas, Size size) {
    const tops = [6.0, 1.0, 7.0, 2.0, 5.0, 0.0];
    final n = math.max(4, (size.width / 72).round());
    final w = size.width / n;
    final p = Path()
      ..moveTo(0, size.height)
      ..lineTo(0, 13);
    for (var i = 0; i < n; i++) {
      p.quadraticBezierTo(w * (i + .5), tops[i % tops.length] - 5, w * (i + 1), 13);
    }
    p
      ..lineTo(size.width, size.height)
      ..close();
    canvas
      ..drawPath(p.shift(const Offset(0, -2)), Paint()..color = _snowShade)
      ..drawPath(p, Paint()..color = Colors.white);
  }

  @override
  bool shouldRepaint(_DriftPainter old) => false;
}

/// Ёлка со звездой и шарами.
class ChristmasTree extends StatelessWidget {
  const ChristmasTree({super.key, this.height = 56});

  final double height;

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: CustomPaint(size: Size(height * .7, height), painter: const _TreePainter()),
      );
}

class _TreePainter extends CustomPainter {
  const _TreePainter();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 70, size.height / 100);
    canvas.drawRect(const Rect.fromLTWH(30, 86, 10, 14), Paint()..color = const Color(0xFF7B4A2B));
    void tier(double top, double bottom, double half, Color c) => canvas.drawPath(
          Path()
            ..moveTo(35, top)
            ..lineTo(35 + half, bottom)
            ..quadraticBezierTo(35, bottom + 7, 35 - half, bottom)
            ..close(),
          Paint()..color = c,
        );
    tier(46, 86, 33, const Color(0xFF17693A));
    tier(28, 63, 26, _green);
    tier(12, 40, 18, const Color(0xFF27A05A));
    const balls = [
      (Offset(29, 34), Color(0xFFE5484D)),
      (Offset(42, 37), _gold),
      (Offset(22, 57), _gold),
      (Offset(37, 54), Color(0xFF4A8BF5)),
      (Offset(49, 59), Color(0xFFE5484D)),
      (Offset(17, 80), Color(0xFF4A8BF5)),
      (Offset(32, 76), Color(0xFFE5484D)),
      (Offset(47, 81), _gold),
    ];
    for (final (o, c) in balls) {
      canvas.drawCircle(o, 3.2, Paint()..color = c);
    }
    final star = Path();
    for (var i = 0; i < 10; i++) {
      final a = -math.pi / 2 + i * math.pi / 5;
      final r = i.isEven ? 10.0 : 4.4;
      final o = Offset(35 + math.cos(a) * r, 11 + math.sin(a) * r);
      i == 0 ? star.moveTo(o.dx, o.dy) : star.lineTo(o.dx, o.dy);
    }
    canvas.drawPath(star..close(), Paint()..color = _gold);
  }

  @override
  bool shouldRepaint(_TreePainter old) => false;
}

/// Две коробки с лентами.
class GiftBoxes extends StatelessWidget {
  const GiftBoxes({super.key});

  @override
  Widget build(BuildContext context) => const CustomPaint(size: Size(50, 28), painter: _GiftPainter());
}

class _GiftPainter extends CustomPainter {
  const _GiftPainter();

  @override
  void paint(Canvas canvas, Size size) {
    void box(Rect r, Color body, Color ribbon) {
      final rib = Paint()..color = ribbon;
      final bow = Paint()
        ..color = ribbon
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2;
      canvas
        ..drawOval(Rect.fromCenter(center: r.topCenter + const Offset(-4, -2.5), width: 7, height: 5), bow)
        ..drawOval(Rect.fromCenter(center: r.topCenter + const Offset(4, -2.5), width: 7, height: 5), bow)
        ..drawRRect(RRect.fromRectAndRadius(r, const Radius.circular(2.5)), Paint()..color = body)
        ..drawRect(Rect.fromCenter(center: r.center, width: 4, height: r.height), rib)
        ..drawRect(Rect.fromLTWH(r.left, r.top + r.height * .32, r.width, 3), rib);
    }

    box(const Rect.fromLTWH(0, 6, 25, 22), const Color(0xFFE5484D), _gold);
    box(const Rect.fromLTWH(28, 10, 21, 18), const Color(0xFF2F6FDB), Colors.white);
  }

  @override
  bool shouldRepaint(_GiftPainter old) => false;
}
