import 'dart:convert';

import 'package:chess_studio/main.dart' as app;
import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/board.dart';
import 'package:chess_studio/clock.dart';
import 'package:chess_studio/history.dart';
import 'package:chess_studio/strings.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

http.Response ok(Object value) =>
    http.Response.bytes(utf8.encode(jsonEncode(value)), 200);
Map<String, dynamic> snapshot(int n, {bool finished = false}) => {
  'state': finished ? 'finished' : 'playing',
  'id': 'game1',
  'version': finished ? n + 1 : n,
  'mode': 'random',
  'myWhite': false,
  'white': 'Rival',
  'black': 'Player',
  'fen': study[n],
  'moves': studyMoves.take(n).toList(),
  'rated': true,
  'timeControl': '10+5',
  'legal': ['f1b5'],
  'whiteMs': 600000 - n * 1000,
  'blackMs': 599000,
  if (finished) 'result': '1-0',
  if (finished) 'reason': 'timeout',
};
http.Response positions() => ok({
  'initialFen': study.first,
  'items': [
    for (int i = 0; i < 5; i++)
      {
        'ply': i + 1,
        'fen': study[i + 1],
        'uci': studyMoves[i],
        'san': '#${i + 1}',
      },
  ],
});

void main() {
  tearDown(() {
    api.transport?.close();
    api.transport = null;
    api.accessToken = null;
  });
  for (final lang in ['ar', 'en']) {
    testWidgets(
      'Browse a live game through an incoming move and timeout in $lang',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = lang == 'ar'
            ? const Size(360, 800)
            : const Size(1440, 900);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        SharedPreferences.setMockInitialValues({'language': lang});
        String tr(String s) => lang == 'ar' ? translations[s]! : s;
        var current = snapshot(3);
        int historyReads = 0;
        api.transport = MockClient((r) async {
          switch (r.url.path) {
            case '/v1/time-controls':
              return ok({
                'items': [
                  {'id': '10+5'},
                ],
              });
            case '/v1/auth/google/available':
              return ok({'enabled': false});
            case '/v1/auth/login':
              return ok({'token': 'mock', 'userId': 3});
            case '/v1/me':
              return ok({
                'name': 'Player',
                'rating': 1000,
                'ratings': {},
                'game': current,
              });
            case '/v1/games/game1':
              return ok(current);
            case '/v1/games/game1/moves':
              historyReads++;
              return positions();
            default:
              fail('Unexpected request ${r.url}');
          }
        });
        await app.main();
        await tester.pumpAndSettle();
        Future<void> press(Finder f, {bool hold = false}) async {
          await tester.ensureVisible(f);
          if (hold) {
            await tester.longPress(f);
          } else {
            await tester.tap(f);
          }
          await tester.pumpAndSettle();
        }

        await press(find.text(tr('Sign in')));
        await tester.enterText(find.byKey(const ValueKey('login')), 'Player');
        await tester.enterText(
          find.byKey(const ValueKey('password')),
          'test-password',
        );
        await press(find.widgetWithText(FilledButton, tr('Sign in')));
        ChessBoard board() =>
            tester.widget<ChessBoard>(find.byType(ChessBoard));
        final earlier = find.byKey(const ValueKey('earlier')),
            later = find.byKey(const ValueKey('later'));
        expect(board().flipped, isTrue);
        expect(board().fen, study[3]);
        final clock = tester.state(find.byType(PlayerClock).first);
        await press(earlier);
        expect(board().fen, study[2]);
        expect(board().onSquare, isNull);
        expect(board().lastMove, studyMoves[1]);
        expect(find.text(tr('Offer draw')), findsNothing);
        expect(tester.state(find.byType(PlayerClock).first), same(clock));
        current = snapshot(4);
        await tester.pump(const Duration(seconds: 3));
        await tester.pumpAndSettle();
        expect(board().fen, study[2]);
        expect(find.text('2 / 4'), findsOneWidget);
        expect(
          tester
              .widget<PlayerClock>(find.byType(PlayerClock).first)
              .snapshot['fen'],
          study[4],
        );
        expect(find.text('09:56'), findsOneWidget);
        await press(earlier, hold: true);
        expect(board().fen, study.first);
        await press(later, hold: true);
        expect(board().fen, study[4]);
        expect(board().onSquare, isNotNull);
        await press(find.byKey(const ValueKey('ply-1')));
        expect(board().fen, study[1]);
        expect(historyReads, 1);
        current = snapshot(4, finished: true);
        await tester.pump(const Duration(seconds: 3));
        await tester.pumpAndSettle();
        expect(board().fen, study[1]);
        expect(find.text(tr('Game complete')), findsOneWidget);
        await press(find.text(tr('Go to final position')));
        expect(board().fen, study[4]);
        expect(board().onSquare, isNull);
        await tester.pumpWidget(const SizedBox());
      },
    );
  }
  testWidgets(
    'Saved game retries, flips and retains ply without new requests',
    (tester) async {
      var reads = 0;
      api.transport = MockClient(
        (r) async => ++reads == 1 ? http.Response('{}', 503) : positions(),
      );
      await tester.pumpWidget(
        const MaterialApp(home: ReplayPage(id: 'one', flipped: true)),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Retry'));
      await tester.pumpAndSettle();
      final next = find.byKey(const ValueKey('later'));
      await tester.ensureVisible(next);
      await tester.longPress(next);
      await tester.pumpAndSettle();
      ChessBoard board() => tester.widget<ChessBoard>(find.byType(ChessBoard));
      expect(board().fen, study.last);
      expect(board().flipped, isTrue);
      await tester.tap(find.byTooltip('Flip board'));
      await tester.pumpAndSettle();
      expect(board().flipped, isFalse);
      expect(board().fen, study.last);
      expect(reads, 2);
    },
  );
}
