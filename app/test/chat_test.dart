import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/chat.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  testWidgets('Game chat never sends receipts and clears on timeout', (
    tester,
  ) async {
    final calls = <String>[];
    api.transport = MockClient((r) async {
      calls.add(r.method + ' ' + r.url.path);
      return calls.length == 1
          ? http.Response(
              jsonEncode({
                'items': [
                  {'id': 1, 'mine': false, 'body': 'temporary'},
                  {'id': 2, 'mine': true, 'body': 'reply'},
                ],
              }),
              200,
            )
          : http.Response('{"detail":"Game chat ended."}', 410);
    });
    addTearDown(() {
      api.transport?.close();
      api.transport = null;
    });
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: ChatThread(path: '/games/id/chat', temporary: true),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('temporary'), findsOneWidget);
    expect(find.text('Sent'), findsNothing);
    await tester.pump(const Duration(seconds: 4));
    await tester.pumpAndSettle();
    expect(calls, ['GET /v1/games/id/chat', 'GET /v1/games/id/chat']);
    expect(find.text('temporary'), findsNothing);
    expect(find.byIcon(Icons.send), findsNothing);
  });

  for (final lang in ['ar', 'en']) {
    testWidgets('Chat receipts, retry and revoked access $lang', (
      tester,
    ) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = lang == 'ar'
          ? const Size(320, 680)
          : const Size(1100, 800);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      int tries = 0;
      bool denied = false;
      final reads = <dynamic>[];
      api.transport = MockClient((r) async {
        http.Response ok(Object o) =>
            http.Response.bytes(utf8.encode(jsonEncode(o)), 200);
        if (denied) return http.Response('{"detail":"Chat unavailable."}', 403);
        if (r.url.path.endsWith('/read')) {
          reads.add(jsonDecode(r.body)['ids']);
          return ok({});
        }
        if (r.method == 'POST') {
          expect(jsonDecode(r.body)['body'], 'move');
          if (++tries == 1) return http.Response('{}', 503);
          return ok({'id': 3});
        }
        if (r.url.path.endsWith('/Ava')) return ok({'items': []});
        return ok({
          'items': switch (r.url.queryParameters['after']) {
            null => [
              {'id': 1, 'mine': true, 'body': 'first'},
              {'id': 2, 'mine': false, 'body': 'second'},
            ],
            '2' => [
              {'id': 3, 'mine': true, 'body': 'move'},
            ],
            _ => [],
          },
        });
      });
      addTearDown(() {
        api.transport?.close();
        api.transport = null;
      });
      await tester.pumpWidget(
        MaterialApp(
          locale: Locale(lang),
          supportedLocales: const [Locale('en'), Locale('ar')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: const ChatPage(user: 'Rival', friends: ['Rival', 'Ava']),
        ),
      );
      await tester.pumpAndSettle();
      expect(reads, [
        [2],
      ]);
      await tester.enterText(find.byType(TextField).last, 'move');
      for (int i = 0; i < 2; i++) {
        await tester.tap(find.byIcon(Icons.send));
        await tester.pumpAndSettle();
        expect(
          tester
              .widget<TextField>(find.byType(TextField).last)
              .controller!
              .text,
          i == 0 ? 'move' : '',
        );
      }
      expect(find.text('move'), findsOneWidget);
      denied = true;
      await tester.pump(const Duration(seconds: 4));
      await tester.pumpAndSettle();
      expect(find.text('second'), findsNothing);
      expect(find.byIcon(Icons.send), findsNothing);
      if (lang == 'en') {
        denied = false;
        await tester.tap(find.text('Ava'));
        await tester.pumpAndSettle();
        expect(find.text('Start a conversation'), findsOneWidget);
      }
      await tester.pumpWidget(const SizedBox());
    });
  }
}
