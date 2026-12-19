import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/social.dart';
import 'package:chess_studio/strings.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final lang in ['en', 'ar']) {
    testWidgets('Friend actions and challenge settings in $lang', (
      tester,
    ) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = lang == 'ar'
          ? const Size(320, 680)
          : const Size(1100, 840);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var state = 'matches', joined = 0, sent = 0;
      bool invited = false;
      final actions = <Map>[];
      final paths = <String>[];
      String tr(String key) => lang == 'ar' ? translations[key]! : key;
      http.Response ok(Object v) =>
          http.Response.bytes(utf8.encode(jsonEncode(v)), 200);
      api.transport = MockClient((r) async {
        if (r.method == 'GET') {
          return ok({
            if (state != 'matches' || r.url.queryParameters['q'] == 'Ri')
              state: [
                {'username': 'Rival', 'country': 'EG'},
              ],
            if (invited)
              'challenges': [
                {
                  'id': 4,
                  'username': 'Rival',
                  'sent': false,
                  'rated': true,
                  'timeControl': '2+1.5',
                  'remaining': 290,
                },
              ],
          });
        }
        final body = jsonDecode(utf8.decode(r.bodyBytes));
        actions.add(body);
        paths.add(r.url.path);
        state = switch (body['action']) {
          'request' => 'outgoing',
          'cancel' => 'incoming',
          'accept' => 'friends',
          'block' => 'blocked',
          'unblock' => 'matches',
          _ => state,
        };
        return ok({'ok': true});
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
          home: Scaffold(
            body: SingleChildScrollView(
              child: FriendsPanel(
                clocks: const ['10+5', '2+1.5'],
                onMatch: () => joined++,
                onSent: () => sent++,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      Future<void> tap(Finder f) async {
        await tester.ensureVisible(f);
        await tester.pumpAndSettle();
        await tester.tap(f);
        await tester.pumpAndSettle();
      }

      Future<void> button(String label) => tap(find.text(tr(label)).last);
      await tester.enterText(find.byType(TextField), 'Ri');
      await tap(find.byTooltip(tr('Search')));
      await button('Add friend');
      expect(actions.last, {'username': 'Rival', 'action': 'request'});
      await button('Cancel request');
      await button('Accept');
      expect(actions.last['action'], 'accept');
      await button('Challenge');
      await tap(find.byType(DropdownButton<String>));
      await tap(find.text('2+1.5').last);
      await tap(find.byType(Switch));
      await button('Send challenge');
      expect(actions.last, {
        'username': 'Rival',
        'rated': true,
        'timeControl': '2+1.5',
      });
      expect(sent, 1);
      await tap(find.byTooltip(tr('Player options')));
      await button('Report');
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, tr('Submit report')),
            )
            .onPressed,
        isNull,
      );
      await tester.enterText(find.byType(TextField).last, ' إساءة ');
      await button('Submit report');
      expect(actions.last['reason'], 'إساءة');
      await tap(find.byTooltip(tr('Player options')));
      await button('Block');
      await button('Confirm');
      expect(find.text(tr('Blocked players')), findsOneWidget);
      await button('Unblock');
      await button('Confirm');
      expect(actions.last['action'], 'unblock');
      invited = true;
      state = 'friends';
      await tester.pump(const Duration(seconds: 6));
      await tester.pumpAndSettle();
      await button('Accept');
      expect(paths.last, '/v1/challenges/4/accept');
      expect(joined, 1);
      await tester.pumpWidget(const SizedBox());
    });
  }
}
