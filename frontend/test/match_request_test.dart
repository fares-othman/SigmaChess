import 'dart:convert';
import 'dart:async';

import 'package:chess_studio/main.dart' as app;
import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/navigation.dart';
import 'package:chess_studio/board.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final mobile in [true, false]) {
    testWidgets(
      'One rated match request from ${mobile ? "Arabic phone" : "English desktop"}',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = mobile
            ? const Size(360, 800)
            : const Size(1440, 900);
        addTearDown(tester.view.resetDevicePixelRatio);
        addTearDown(tester.view.resetPhysicalSize);
        SharedPreferences.setMockInitialValues({
          'language': mobile ? 'ar' : 'en',
        });
        final requests = <http.Request>[];
        final response = Completer<http.Response>();
        http.Response ok(Object value) =>
            http.Response.bytes(utf8.encode(jsonEncode(value)), 200);
        api.transport = MockClient((r) async {
          switch (r.url.path) {
            case '/v1/time-controls':
              return ok({
                'items': [
                  {'id': '10+5'},
                  {'id': '2+1.5'},
                ],
              });
            case '/v1/auth/google/available':
              return ok({'enabled': false});
            case '/v1/auth/login':
              return ok({'token': 'test-session', 'userId': 3});
            case '/v1/me':
              return ok({
                'name': 'Player',
                'rating': 1000,
                'ratings': {},
                'game': null,
              });
            case '/v1/games':
              requests.add(r);
              return response.future;
            default:
              fail('Unexpected request ${r.url}');
          }
        });
        addTearDown(() {
          api.transport?.close();
          api.transport = null;
          api.accessToken = null;
        });
        await app.main();
        await tester.pumpAndSettle();
        final login = mobile ? 'تسجيل الدخول' : 'Sign in';
        Future<void> tap(Finder f) async {
          await tester.ensureVisible(f);
          await tester.tap(f);
          await tester.pumpAndSettle();
        }

        await tap(find.text(login));
        await tester.enterText(find.byKey(const ValueKey('login')), 'Player');
        await tester.enterText(
          find.byKey(const ValueKey('password')),
          'test-password',
        );
        await tap(find.widgetWithText(FilledButton, login));
        await tap(find.text(mobile ? 'خصم عشوائي' : 'Random opponent'));
        await tap(find.byType(DropdownButton<String>));
        await tap(find.textContaining('2+1.5').last);
        final submit = find.text(mobile ? 'ابحث عن خصم' : 'Find opponent');
        await tester.tap(submit);
        await tester.tap(submit);
        await tester.pump();
        expect(requests, hasLength(1));
        expect(requests.single.headers['Authorization'], 'Bearer test-session');
        expect(jsonDecode(requests.single.body), {
          'mode': 'random',
          'timeControl': '2+1.5',
          'rated': true,
          'guest': 'Guest',
          'code': '',
        });
        response.complete(
          ok({
            'state': 'finished',
            'mode': 'random',
            'myWhite': true,
            'white': 'Player',
            'black': 'Rival',
            'fen': startFen,
            'moves': [],
            'rated': true,
            'timeControl': '2+1.5',
            'reason': 'resign',
            'result': '1-0',
          }),
        );
        await tester.pumpAndSettle();
        expect(find.byType(SectionTabs), findsNothing);
        expect(find.text(mobile ? 'استسلام' : 'Resignation'), findsOneWidget);
        await tap(find.text(mobile ? 'العودة للعب' : 'Back to play'));
        expect(find.byType(PlayChooser), findsOneWidget);
        await tester.pumpWidget(const SizedBox());
      },
    );
  }
}
