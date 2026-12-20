import 'dart:async';
import 'dart:convert';
import 'dart:io';

import '../lib/config.dart';
import '../lib/live.dart';

void check(bool condition, String what) {
  if (!condition) throw StateError(what);
}

Future<void> main() async {
  if (Uri.parse(apiUrl).host != '127.0.0.1')
    throw StateError('Loopback tests only');
  final credentials = jsonDecode((await stdin.transform(utf8.decoder).join()));
  final white = credentials[0] as String, black = credentials[1] as String;
  final joined = Completer<void>(),
      captured = Completer<void>(),
      recovered = Completer<void>();
  final updates = LiveGame((game) {
    if (game['state'] == 'playing' && !joined.isCompleted) joined.complete();
    if (game['ply'] == 2 && !captured.isCompleted) captured.complete();
    if (game['ply'] == 3 && !recovered.isCompleted) recovered.complete();
  });
  const timeout = Duration(seconds: 12);
  try {
    accessToken = white;
    final lobby = await request(
      '/games',
      body: {'mode': 'friend', 'timeControl': '2+1.5'},
    );
    final path = '/games/${lobby['id']}';
    unawaited(updates.follow(lobby));
    await Future.delayed(const Duration(milliseconds: 600));
    check(updates.active, 'No initial subscription');
    accessToken = black;
    await request(
      '/games',
      body: {'mode': 'friend', 'code': lobby['code'], 'timeControl': '2+1.5'},
    );
    await joined.future.timeout(timeout);
    Future<Map<String, dynamic>> play(int ply, String move) async {
      accessToken = ply.isEven ? white : black;
      return request(
        '$path/moves',
        body: {
          'commandId': 'dart-$ply',
          'expectedVersion': ply,
          'expectedPly': ply,
          'uci': move,
        },
      );
    }

    await play(0, 'e2e4');
    await play(1, 'd7d5');
    await captured.future.timeout(timeout);
    final review = await request('$path/moves');
    check(
      review['items'].length == 2 &&
          review['items'][1]['ply'] == 2 &&
          review['items'][1]['uci'] == 'd7d5',
      'Missing in-game history',
    );
    updates.close();
    final take = await play(2, 'e4d5');
    final retry = await play(2, 'e4d5');
    check(
      take['whiteMs'] == retry['whiteMs'] && retry['ply'] == 3,
      'Changed receipt',
    );
    unawaited(updates.follow(lobby));
    await recovered.future.timeout(timeout);
    final done = await request('$path/leave', body: {'cancelOnly': false});
    check(done['result'] == '0-1', 'Missing final result');
    accessToken = black;
    final history = await request('/me/history');
    check(history['items'][0]['id'] == lobby['id'], 'Missing history');
    final opponent = history['items'][0]['opponent'];
    final filter = '/me/history?opponent=$opponent&speed=Bullet&mode=friend';
    final wins = await request('$filter&outcome=win');
    check(
      wins['items'].single['id'] == lobby['id'] && wins['record']['win'] == 1,
      'Wrong result for black',
    );
    final profile = wins['profile'] as Map;
    check(
      profile.length == 4 &&
          profile.containsKey('photo') &&
          profile['photo'] == null &&
          profile['username'] == opponent &&
          profile['country'] == 'EG' &&
          profile['ratings'].length == 6,
      'Unexpected public profile',
    );
    final losses = await request('$filter&outcome=loss');
    check(
      losses['items'].isEmpty && losses['record']['win'] == 1,
      'Result filter changed totals',
    );
    final older = await request(
      '$filter&before=${wins['items'].single['cursor_id']}',
    );
    check(
      older['items'].isEmpty && older['record']['win'] == 1,
      'Cursor changed totals',
    );
    final other = await request('/me/history?opponent=$opponent&speed=Rapid');
    check(
      other['items'].isEmpty && other['record']['win'] == 0,
      'Wrong speed filter',
    );
    accessToken = white;
    final own = await request('/me/history?outcome=loss');
    check(own['items'].single['id'] == lobby['id'], 'Wrong result for white');
    print(
      'Dart REST + WebSocket OK for pairing, moves, retry, reconnect, result and history.',
    );
  } finally {
    updates.close();
    accessToken = null;
  }
}
