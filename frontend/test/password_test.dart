import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/password.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final ar in [false, true]) {
    testWidgets(
      'Code before password, confirmation, expiry and logout ar=$ar',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = ar
            ? const Size(320, 680)
            : const Size(1100, 810);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        int sends = 0, changes = 0, done = 0;
        final requests = <Map>[];
        api.transport = MockClient((r) async {
          requests.add(jsonDecode(r.body));
          if (r.url.path.endsWith('/send')) {
            sends++;
            return http.Response(
              '{"sent":true,"email":"p***@example.org"}',
              200,
            );
          }
          if (r.url.path.endsWith('/verify')) {
            return http.Response('{"grant":"test-only"}', 200);
          }
          changes++;
          if (changes == 1)
            return http.Response('{"detail":"Verify your email again."}', 400);
          return http.Response('{"changed":true}', 200);
        });
        addTearDown(() {
          api.transport?.close();
          api.transport = null;
        });
        await tester.pumpWidget(
          MaterialApp(
            locale: Locale(ar ? 'ar' : 'en'),
            supportedLocales: const [Locale('en'), Locale('ar')],
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
            home: Scaffold(
              body: SingleChildScrollView(
                child: ChangePassword(
                  onExpired: () => fail("unexpected expiry"),
                  onBack: () {},
                  onChanged: () => done++,
                ),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        Future<void> press(Finder f) async {
          await tester.ensureVisible(f);
          await tester.pumpAndSettle();
          await tester.tap(f);
          await tester.pumpAndSettle();
        }

        for (int i = 0; i < 2; i++) {
          if (i == 1) await press(find.byType(TextButton));
          expect(sends, i + 1);
          expect(find.byType(TextField), findsOneWidget);
          await tester.enterText(find.byType(TextField), '012345');
          await press(find.byType(FilledButton));
          expect(requests.last, {'code': '012345'});
          expect(find.byType(TextField), findsNWidgets(2));
          await tester.enterText(
            find.byType(TextField).first,
            'test-secret-123',
          );
          await tester.enterText(find.byType(TextField).last, 'different');
          await press(find.byType(FilledButton));
          expect(changes, i);
          await tester.enterText(
            find.byType(TextField).last,
            'test-secret-123',
          );
          await press(find.byType(FilledButton));
          expect(requests.last, {
            'grant': 'test-only',
            'password': 'test-secret-123',
          });
          expect(done, i);
        }
      },
    );
  }
}
