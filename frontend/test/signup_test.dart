import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/account.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:chess_studio/strings.dart';

void main() {
  for (final ar in [false, true]) {
    testWidgets(
      'Registration sends one complete profile, photo optional, ar=$ar',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = ar
            ? const Size(320, 680)
            : const Size(1100, 810);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final posts = <Map>[];
        api.transport = MockClient((r) async {
          if (r.method == 'GET') return http.Response('{"enabled":false}', 200);
          posts.add(jsonDecode(utf8.decode(r.bodyBytes)));
          return http.Response('{"verificationRequired":true}', 201);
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
            home: const Scaffold(body: AccountForm()),
          ),
        );
        await tester.pumpAndSettle();
        Future<void> tap(String title) async {
          final f = find.text(ar ? translations[title]! : title);
          await tester.ensureVisible(f);
          await tester.pumpAndSettle();
          await tester.tap(f);
          await tester.pumpAndSettle();
        }

        const credentials = {
          'username': 'player',
          'email': 'p@example.org',
          'password': 'test-password',
        };
        const extra = {
          'firstName': 'علي',
          'lastName': 'Test',
          'birthDate': '2000-01-02',
          'country': 'EG',
        };
        await tap('Create account');
        for (final e in credentials.entries) {
          await tester.enterText(find.byKey(ValueKey(e.key)), e.value);
        }
        await tap('Continue');
        await tap('Save and continue');
        expect(posts, isEmpty);
        for (final e in extra.entries) {
          await tester.enterText(find.byKey(ValueKey(e.key)), e.value);
        }
        await tap('Edit credentials');
        await tap('Continue');
        await tap('Save and continue');
        expect(posts, [
          {...credentials, ...extra},
        ]);
        expect(find.byKey(const ValueKey('code')), findsOneWidget);
      },
    );
  }
}
