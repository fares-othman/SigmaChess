import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/history.dart';
import 'package:chess_studio/history_filters.dart';
import 'package:chess_studio/strings.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final lang in ['ar', 'en']) {
    testWidgets('Profile, filters, paging and reset in $lang', (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = lang == 'ar'
          ? const Size(320, 640)
          : const Size(1280, 900);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);
      String tr(String key) => lang == 'ar' ? translations[key]! : key;
      final calls = <Map<String, String>>[];
      api.transport = MockClient((r) async {
        final query = r.url.queryParameters;
        calls.add(query);
        final filtered = query.containsKey('opponent');
        final page = query.containsKey('before');
        return http.Response.bytes(
          utf8.encode(
            jsonEncode({
              'items': [
                if (filtered)
                  {
                    'id': page ? 'two' : 'one',
                    'opponent': 'Rival',
                    'color': 'black',
                    'category': 'Bullet',
                    'mode': 'friend',
                    'result': '0-1',
                    'outcome': 'win',
                    'end_reason': 'resign',
                    'rating_before': 1000,
                    'rating_after': 1012,
                  },
              ],
              'next': filtered && !page ? 34 : null,
              if (filtered) 'record': {'win': 2, 'draw': 0, 'loss': 0},
              if (filtered)
                'profile': {
                  'username': 'Rival',
                  'country': 'EG',
                  'ratings': {'Rapid': 1270, 'Bullet_AI': 1042},
                },
            }),
          ),
          200,
        );
      });
      addTearDown(() {
        api.transport?.close();
        api.transport = null;
      });
      await tester.pumpWidget(
        MaterialApp(
          locale: Locale(lang),
          supportedLocales: const [Locale('ar'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: const HistoryPage(ratings: {'Rapid': 1000}),
        ),
      );
      await tester.pumpAndSettle();
      Future<void> tap(Finder f) async {
        await tester.ensureVisible(f);
        await tester.pumpAndSettle();
        await tester.tap(f);
        await tester.pumpAndSettle();
      }

      await tap(find.byTooltip(tr('Filter games')));
      final name = find.byKey(const ValueKey('opponent'));
      await tester.enterText(name, 'a!');
      await tap(find.text(tr('Apply filters')));
      expect(find.text(tr('Check the username.')), findsOneWidget);
      expect(calls, hasLength(1));
      await tester.enterText(name, ' Rival ');
      await tap(find.byKey(const ValueKey('speed')));
      await tap(find.text(tr('Bullet')).last);
      await tap(find.text(tr('Apply filters')));
      expect(calls.last, {'speed': 'Bullet', 'opponent': 'Rival'});
      expect(find.text('Rival · EG'), findsOneWidget);
      expect(find.text('1042'), findsOneWidget);
      expect(find.byType(RatingsTable), findsNWidgets(2));
      final more = find.text(tr('More games'));
      await tester.scrollUntilVisible(
        more,
        140,
        scrollable: find.byType(Scrollable).first,
      );
      await tap(more);
      expect(calls.last, {
        'speed': 'Bullet',
        'opponent': 'Rival',
        'before': '34',
      });
      expect(find.byType(ListTile), findsNWidgets(2));
      final clear = find.text(tr('Clear filters'));
      await tester.scrollUntilVisible(
        clear,
        -140,
        scrollable: find.byType(Scrollable).first,
      );
      await tap(clear);
      expect(calls.last, isEmpty);
      expect(find.text('Rival · EG'), findsNothing);
      expect(find.byType(RatingsTable), findsOneWidget);
    });
  }
}
