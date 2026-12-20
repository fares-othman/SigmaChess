import 'dart:async';

import 'package:chess_studio/live_review.dart';
import 'package:chess_studio/board.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> history(int count) => {
  'initialFen': study.first,
  'items': [
    for (int i = 0; i < count; i++)
      {'ply': i + 1, 'uci': studyMoves[i], 'fen': study[i + 1]},
  ],
};

void main() {
  test(
    'A late move never shifts the pinned position or causes a duplicate fetch',
    () async {
      final pending = Completer<Map<String, dynamic>>();
      int requests = 0;
      final cursor = LiveReview(
        fetch: (_) {
          requests++;
          return pending.future;
        },
      )..bind('one');
      final first = cursor.seek(1, studyMoves.take(2).toList());
      await cursor.seek(0, studyMoves);
      cursor.bind('one');
      pending.complete(history(4));
      await first;
      expect(cursor.ply, 1);
      expect(cursor.fen, study[1]);
      await cursor.seek(0, studyMoves);
      expect(cursor.fen, study.first);
      await cursor.seek(2, studyMoves);
      expect(requests, 1);
      expect(cursor.fen, study[2]);
      await cursor.seek(5, studyMoves);
      expect(cursor.fen, isNull);
      cursor.dispose();
    },
  );
  test('Resume, another match or disposal invalidates pending reads', () async {
    for (final action in ['resume', 'replace', 'dispose']) {
      final pending = Completer<Map<String, dynamic>>();
      final cursor = LiveReview(fetch: (_) => pending.future)..bind('one');
      final read = cursor.seek(2, studyMoves);
      if (action == 'resume') cursor.resume();
      if (action == 'replace') cursor.bind('two');
      if (action == 'dispose') cursor.dispose();
      pending.complete(history(5));
      await read;
      expect(cursor.browsing, isFalse);
      if (action != 'dispose') cursor.dispose();
    }
  });
  test('A mismatched or missing move keeps the last verified board and allows retry', () async {
    int attempt = 0;
    final cursor = LiveReview(
      fetch: (_) async {
        attempt++;
        if (attempt == 1) return history(1);
        if (attempt == 2) {
          final data = history(4);
          data['items'][1]['uci'] = 'g8f6';
          return data;
        }
        if (attempt == 3) throw Exception('offline');
        return history(4);
      },
    )..bind('one');
    await cursor.seek(1, studyMoves);
    for (int i = 0; i < 2; i++) {
      await cursor.seek(3, studyMoves);
      expect(cursor.fen, study[1]);
      expect(cursor.failed, isTrue);
    }
    await cursor.seek(3, studyMoves);
    expect(cursor.fen, study[3]);
    expect(cursor.failed, isFalse);
    cursor.dispose();
  });
}
