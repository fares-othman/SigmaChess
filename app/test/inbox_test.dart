import 'dart:convert';

import 'package:chess_studio/config.dart' as api;
import 'package:chess_studio/inbox.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  for (final ar in [false, true]) {
    testWidgets('System messages, retry, history and receipts ar=$ar', (
      tester,
    ) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = ar
          ? const Size(320, 700)
          : const Size(1200, 800);
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      int count = -1, attempts = 0;
      bool back = false;
      final paths = <String>[];
      api.transport = MockClient((r) async {
        paths.add(r.url.toString());
        if (++attempts == 1) return http.Response('{}', 503);
        if (r.method == 'POST') return http.Response('{"unread":0}', 200);
        final older = r.url.queryParameters['before'] == '2';
        return http.Response(
          jsonEncode({
            'items': [
              {
                'id': older ? 1 : 2,
                'title': older ? 'Account update' : 'Welcome to Sigma Chess',
                'body': older ? 'Your password was changed.' : 'Your account is ready. Play your first game or find a friend.',
                'created_at': older ? null : '2026-12-19T12:00:00',
                'read_at': older ? '2026-12-19T11:00:00' : null,
              },
            ],
            'more': !older,
            'unread': older ? 0 : 1,
          }),
          200,
        );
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
              child: SystemInbox(
                onBack: () => back = true,
                onCount: (n) => count = n,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(count, -1);
      await tester.tap(find.byIcon(Icons.refresh));
      await tester.pumpAndSettle();
      expect(count, 1);
      expect(
        find.text(ar ? 'مرحبًا بك في سيجما تشيس' : 'Welcome to Sigma Chess'),
        findsOneWidget,
      );
      await tester.tap(find.byType(TextButton));
      await tester.pumpAndSettle();
      expect(count, 0);
      expect(paths.last, '/v1/notifications/2/read');
      await tester.tap(find.byType(OutlinedButton));
      await tester.pumpAndSettle();
      expect(paths.last, '/v1/notifications?before=2');
      expect(find.text(ar ? 'تحديث الحساب' : 'Account update'), findsOneWidget);
      expect(find.byType(OutlinedButton), findsNothing);
      await tester.tap(find.byType(BackButton));
      expect(back, isTrue);
    });
  }
}
