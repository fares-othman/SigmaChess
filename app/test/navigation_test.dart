import 'package:chess_studio/main.dart' as app;
import 'package:chess_studio/board.dart';
import 'package:chess_studio/navigation.dart';
import 'package:chess_studio/strings.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  for (final size in [
    const Size(320, 640),
    const Size(360, 800),
    const Size(900, 700),
    const Size(1440, 900),
  ]) {
    for (final lang in ['en', 'ar']) {
      testWidgets(
        'Navigation, invitation draft and unavailable features $size $lang',
        (tester) async {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          SharedPreferences.setMockInitialValues({'language': lang});
          await app.main();
          await tester.pumpAndSettle();
          String label(String key) => lang == 'ar' ? translations[key]! : key;
          Future<void> tap(String key) async {
            final f = find.text(label(key)).hitTestable().first;
            await tester.tap(f);
            await tester.pumpAndSettle();
            expect(tester.takeException(), isNull);
          }

          expect(find.byType(PlayChooser), findsOneWidget);
          final bar = tester.getCenter(find.byType(SectionTabs));
          expect(
            bar.dy,
            size.width < 900
                ? greaterThan(size.height / 2)
                : lessThan(size.height / 2),
          );
          expect(
            find.byType(NavigationBar),
            size.width < 900 ? findsOneWidget : findsNothing,
          );
          await tap('Puzzles');
          expect(find.text(label('Coming soon')), findsOneWidget);
          await tap('Back to play');
          for (final item in ['Themes', 'Subscription']) {
            await tap('Menu');
            await tap(item);
            expect(find.text(label('Coming soon')), findsOneWidget);
            await tap('Back to play');
            expect(find.byType(PlayChooser), findsOneWidget);
          }
          await tap('Friends');
          await tap('Challenge a friend');
          await tester.enterText(find.byType(TextField), 'ACE123');
          await tester.tap(find.byType(Switch));
          await tester.pumpAndSettle();
          await tap('Menu');
          await tap('Play');
          expect(find.text('ACE123'), findsOneWidget);
          expect(tester.widget<Switch>(find.byType(Switch)).value, isTrue);
          await tester.tap(find.byIcon(Icons.language));
          await tester.pumpAndSettle();
          expect(find.text('ACE123'), findsOneWidget);
          expect(
            find.text(lang == 'ar' ? 'Create invitation' : 'إنشاء دعوة'),
            findsOneWidget,
          );
          expect(tester.widget<Switch>(find.byType(Switch)).value, isTrue);
          await tester.binding.handlePopRoute();
          await tester.pumpAndSettle();
          expect(find.byType(PlayChooser), findsOneWidget);
        },
      );
    }
  }
  testWidgets('Resize during setup keeps the guest and opening preview', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(320, 640);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await app.main();
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Shared board'));
    await tester.tap(find.text('Shared board'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Fares');
    tester.view.physicalSize = const Size(1280, 900);
    await tester.pumpAndSettle();
    expect(find.text('Fares'), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
    await tester.tap(find.byTooltip('Previous move'));
    await tester.pumpAndSettle();
    expect(tester.widget<ChessBoard>(find.byType(ChessBoard)).fen, study[4]);
  });
}
