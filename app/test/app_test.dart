import 'package:shared_preferences/shared_preferences.dart';
import 'package:chess_studio/main.dart' as app;
import 'package:chess_studio/clock.dart';
import 'package:chess_studio/captures.dart';
import 'package:chess_studio/board.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));
  testWidgets('Language persists and Arabic account validation is readable', (
    tester,
  ) async {
    await app.main();
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('العربية'));
    await tester.pumpAndSettle();
    expect((await SharedPreferences.getInstance()).getString('language'), 'ar');
    await tester.pumpWidget(const SizedBox());
    await app.main();
    await tester.pumpAndSettle();
    await tester.tap(find.text('تسجيل الدخول'));
    await tester.pumpAndSettle();
    expect(
      Directionality.of(tester.element(find.byType(AlertDialog))),
      TextDirection.rtl,
    );
    await tester.tap(find.widgetWithText(FilledButton, 'تسجيل الدخول'));
    await tester.pumpAndSettle();
    expect(find.text('أكمل جميع الحقول.'), findsOneWidget);
  });
  for (final size in [const Size(360, 800), const Size(1440, 900)]) {
    testWidgets('Preview and account form at $size', (tester) async {
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await app.main();
      await tester.pumpAndSettle();
      expect(find.byType(ChessBoard), findsOneWidget);
      expect(find.text('Sigma Chess'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.tap(find.text('Sign in'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Create account'));
      await tester.pumpAndSettle();
      expect(find.text('First name'), findsOneWidget);
      expect(find.text('Country'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
  testWidgets('The shared board is always unrated', (tester) async {
    await app.main();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Shared board'));
    await tester.tap(find.text('Shared board'));
    await tester.pumpAndSettle();
    expect(find.text('Rated'), findsNothing);
    expect(find.text('Black player'), findsOneWidget);
  });
  testWidgets('Board reports algebraic squares for either orientation', (
    tester,
  ) async {
    for (final flip in [false, true]) {
      String? picked;
      await tester.pumpWidget(
        MaterialApp(
          home: Center(
            child: SizedBox.square(
              dimension: 320,
              child: ChessBoard(
                fen: startFen,
                flipped: flip,
                onSquare: (s) => picked = s,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tapAt(
        tester.getTopLeft(find.byType(ChessBoard)) + const Offset(20, 20),
      );
      expect(picked, flip ? 'h1' : 'a8');
    }
  });
  test('Clock keeps fractional increments and clamps expired time', () {
    expect(formatClock(120000), '02:00');
    expect(formatClock(1500), '00:02');
    expect(formatClock(-1), '00:00');
  });

  testWidgets('Compact capture row shows the leading material only', (
    tester,
  ) async {
    const sample = {
      'white': ['P', 'R'],
      'black': ['B'],
      'whiteAdvantage': 3,
    };
    for (final black in [false, true]) {
      await tester.pumpWidget(
        MaterialApp(
          home: Center(
            child: SizedBox(
              width: 90,
              child: Captures(material: sample, black: black),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byType(Image), findsNWidgets(black ? 1 : 2));
      expect(find.text(' +3'), black ? findsNothing : findsOneWidget);
      expect(tester.takeException(), isNull);
    }
  });
  testWidgets('Login can recover an unverified or forgotten account', (
    tester,
  ) async {
    await app.main();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Verify email'));
    await tester.pumpAndSettle();
    expect(find.text('Six-digit code'), findsOneWidget);
    expect(find.text('Resend code'), findsOneWidget);
    await tester.tap(find.text('Back to sign in'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Forgot password?'));
    await tester.pumpAndSettle();
    expect(find.text('Request reset code'), findsNWidgets(2));
  });
}
