import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:movex_go/core/widgets/new_year.dart';

void main() {
  tearDown(() => NewYear.clock = DateTime.now);

  test('сезон: 15 декабря — 14 января, год на плашке', () {
    expect(NewYear.activeOn(DateTime(2026, 12, 14, 23, 59)), isFalse);
    expect(NewYear.activeOn(DateTime(2026, 12, 15)), isTrue);
    expect(NewYear.activeOn(DateTime(2027, 1, 14, 23, 59)), isTrue);
    expect(NewYear.activeOn(DateTime(2027, 1, 15)), isFalse);
    expect(NewYear.yearOn(DateTime(2026, 12, 31)), 2027);
    expect(NewYear.yearOn(DateTime(2027, 1, 1)), 2027);
  });

  Widget page({required VoidCallback onTap}) => MaterialApp(
        home: Stack(children: [
          Align(
            alignment: Alignment.bottomCenter,
            child: SnowDrift(
              left: const ChristmasTree(),
              right: const GiftBoxes(),
              child: SnowCap(
                child: HatOn(child: SizedBox(height: 200, child: TextButton(onPressed: onTap, child: const Text('ok')))),
              ),
            ),
          ),
          const Positioned(top: 0, left: 0, right: 0, child: Garland()),
          const Positioned.fill(child: Snowfall()),
        ]),
      );

  testWidgets('снег не перехватывает нажатия и не рушит экран', (tester) async {
    NewYear.clock = () => DateTime(2026, 12, 27);
    var taps = 0;
    await tester.pumpWidget(page(onTap: () => taps++));
    await tester.pump(const Duration(seconds: 2));
    expect(find.byType(SantaHat), findsOneWidget);
    await tester.tap(find.text('ok'));
    expect(taps, 1);
    // Таймеры снега гаснут вместе с экраном
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('вне сезона шапок и ёлок нет', (tester) async {
    NewYear.clock = () => DateTime(2027, 2, 1);
    await tester.pumpWidget(page(onTap: () {}));
    expect(find.byType(SantaHat), findsNothing);
    expect(find.byType(ChristmasTree), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });
}
