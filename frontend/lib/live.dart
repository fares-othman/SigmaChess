import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

import 'config.dart';

/// Uses a fresh socket for each game. The bearer token never enters the URL.
class LiveGame {
  final void Function(Map<String, dynamic>) receive;
  LiveGame(this.receive);
  WebSocketChannel? _socket;
  String? _id;
  int _generation = 0;
  Timer? _ping;
  bool active = false;
  DateTime _last = DateTime.now();

  void close() {
    _generation++;
    _id = null;
    active = false;
    _ping?.cancel();
    _socket?.sink.close();
    _socket = null;
  }

  Future<void> follow(Map<String, dynamic>? game) async {
    if (apiUrl.isEmpty ||
        game == null ||
        !['waiting', 'playing'].contains(game['state']) ||
        accessToken == null) {
      close();
      return;
    }
    final id = game['id'] as String;
    if (id == _id) return;
    close();
    _id = id;
    final generation = _generation;
    try {
      final base = Uri.parse(apiUrl);
      final channel = WebSocketChannel.connect(
        base.replace(
          scheme: base.scheme == 'https' ? 'wss' : 'ws',
          path: '${base.path}/v1/games/$id/live',
        ),
      );
      _socket = channel;
      await channel.ready.timeout(const Duration(seconds: 6));
      if (generation != _generation) return;
      channel.sink.add(jsonEncode({'token': accessToken}));
      _last = DateTime.now();
      _ping = Timer.periodic(const Duration(seconds: 8), (_) {
        if (DateTime.now().difference(_last).inSeconds > 18) {
          close();
          return;
        }
        channel.sink.add('ping');
      });
      await for (final message in channel.stream) {
        if (generation != _generation) return;
        _last = DateTime.now();
        if (message == 'pong') continue;
        final event = jsonDecode(message as String);
        if (event['type'] == 'snapshot' && event['game']['id'] == id) {
          active = true;
          receive(event['game'] as Map<String, dynamic>);
        }
      }
    } catch (_) {
      // The next periodic REST refresh retries the subscription.
    } finally {
      if (generation == _generation) close();
    }
  }
}
