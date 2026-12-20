import 'package:chess_studio/claim.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  testWidgets('Claim sends only the announced move after selection', (
    tester,
  ) async {
    final chosen = <String>[];
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: IntendedClaim(
            moves: const ['f6g8', 'b8c6'],
            onClaim: chosen.add,
          ),
        ),
      ),
    );
    await tester.tap(find.text('Claim draw with a move'));
    await tester.pumpAndSettle();
    expect(chosen, isEmpty);
    await tester.tap(find.text('f6 g8'));
    await tester.pumpAndSettle();
    expect(chosen, ['f6g8']);
  });
}
