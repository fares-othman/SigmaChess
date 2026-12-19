import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/details.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final ar in [false, true]) {
    testWidgets(
      'Account details preserve identifiers and failed edits ar=$ar',
      (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = ar
            ? const Size(320, 680)
            : const Size(1024, 820);
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        int saved = 0;
        final writes = <Map>[];
        api.transport = MockClient((r) async {
          if (r.method == 'GET')
            return http.Response(
              jsonEncode({
                'username': 'sigma',
                'email': 'player@example.org',
                'firstName': 'Old',
                'lastName': 'Name',
                'country': 'Egypt',
                'birthDate': '2001-01-02',
              }),
              200,
            );
          writes.add(jsonDecode(utf8.decode(r.bodyBytes)));
          return writes.length == 1
              ? http.Response('{"detail":"Check profile fields."}', 422)
              : http.Response('{"changed":true}', 200);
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
                child: AccountDetails(onBack: () {}, onSaved: () => saved++),
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(find.text('player@example.org'), findsOneWidget);
        expect(find.byType(TextField), findsNWidgets(4));
        await tester.enterText(find.byType(TextField).first, '  علي  ');
        for (int i = 0; i < 2; i++) {
          final save = find.byType(FilledButton);
          await tester.ensureVisible(save);
          await tester.pumpAndSettle();
          await tester.tap(save);
          await tester.pumpAndSettle();
          expect(saved, i);
          expect(writes.last, {
            'firstName': 'علي',
            'lastName': 'Name',
            'birthDate': '2001-01-02',
            'country': 'Egypt',
          });
        }
      },
    );
  }
}
