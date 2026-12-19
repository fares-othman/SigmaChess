import 'package:shared_preferences/shared_preferences.dart';

import 'strings.dart';

import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import 'clock.dart';
import 'captures.dart';
import 'live.dart';
import 'history.dart';

import 'dart:math';

import 'account.dart';
import 'board.dart';
import 'move_history.dart';
import 'config.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  SharedPreferences? settings;
  try {
    settings = await SharedPreferences.getInstance();
  } catch (_) {
    // Storage may be unavailable in a private browser window.
  }
  runApp(SigmaApp(settings: settings));
}

class SigmaApp extends StatefulWidget {
  const SigmaApp({super.key, this.settings});
  final SharedPreferences? settings;
  @override
  State<SigmaApp> createState() => _SigmaAppState();
}

class _SigmaAppState extends State<SigmaApp> {
  late Locale? locale = switch (widget.settings?.getString('language')) {
    'ar' => const Locale('ar'),
    'en' => const Locale('en'),
    _ => null,
  };

  Future<void> changeLanguage(String code) async {
    setState(() => locale = Locale(code));
    try {
      await widget.settings?.setString('language', code);
    } catch (_) {
      // Keep the selected language for this session.
    }
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    locale: locale,
    supportedLocales: const [Locale('en'), Locale('ar')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    title: 'Sigma Chess',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      scaffoldBackgroundColor: paper,
      colorScheme: ColorScheme.fromSeed(
        seedColor: pine,
        primary: pine,
        surface: paper,
      ),
    ),
    home: Studio(onLanguage: changeLanguage),
  );
}

class Studio extends StatefulWidget {
  const Studio({super.key, required this.onLanguage});
  final ValueChanged<String> onLanguage;
  @override
  State<Studio> createState() => _StudioState();
}

class _StudioState extends State<Studio> {
  Map<String, dynamic>? game;
  String name = 'Guest', selected = '', mode = 'ai', error = '';
  int rating = 1000, step = 5, epoch = 0;
  bool working = false, polling = false;
  Timer? timer;
  late final LiveGame live;
  Map<String, dynamic> ratings = {};
  int refreshTicks = 0;
  Map<String, dynamic>? deferred;
  bool newer(Map<String, dynamic> data) {
    if (game == null || game!['id'] != data['id']) return false;
    if (data['state'] == 'waiting' && game!['state'] != 'waiting') return false;
    return (data['version'] as int) >= (game!['version'] as int);
  }

  void receive(Map<String, dynamic> fresh) {
    if (!mounted || !newer(fresh)) return;
    if (working) {
      deferred = fresh;
      return;
    }
    setState(() {
      if (game?['fen'] != fresh['fen']) selected = '';
      game = fresh;
      error = '';
    });
    if (fresh['state'] == 'finished') live.close();
  }

  int? uid;
  String control = '10+5';
  bool rated = true;
  List<String> controls = [];
  final guest = TextEditingController(text: 'Guest');
  final random = Random.secure();
  final code = TextEditingController();

  @override
  void initState() {
    super.initState();
    live = LiveGame(receive);
    if (connected) {
      loadControls();
      timer = Timer.periodic(const Duration(seconds: 3), (_) {
        if (!live.active || ++refreshTicks % 5 == 0) refreshGame();
      });
    }
  }

  @override
  void dispose() {
    live.close();
    timer?.cancel();
    guest.dispose();
    code.dispose();
    super.dispose();
  }

  Future<void> loadControls() async {
    try {
      final data = await request('/time-controls');
      if (mounted)
        setState(() {
          controls = [for (final item in data['items']) item['id'] as String];
          error = '';
        });
    } catch (e) {
      if (mounted) setState(() => error = e.toString());
    }
  }

  void clearSession() {
    live.close();
    deferred = null;
    accessToken = null;
    epoch++;
    setState(() {
      uid = null;
      working = false;
      game = null;
      selected = '';
      name = 'Guest';
      rating = 1000;
      error = '';
    });
  }

  Future<void> signOut() async {
    try {
      await request('/auth/logout', body: {});
    } catch (e) {
      if (mounted) setState(() => error = 'Could not sign out. Try again.');
      return;
    }
    if (mounted) clearSession();
  }

  Future<void> loadProfile() async {
    final stamp = epoch;
    try {
      final profile = await request('/me');
      if (mounted && epoch == stamp)
        setState(() {
          name = profile['name'];
          rating = profile['rating'];
          ratings = profile['ratings'];
          game = profile['game'];
          live.follow(game);
          error = '';
        });
    } catch (e) {
      if (mounted && epoch == stamp) {
        if (accessToken == null) {
          clearSession();
        } else {
          setState(() => error = e.toString());
        }
      }
    }
  }

  Future<void> refreshGame() async {
    final g = game, stamp = epoch;
    if (working ||
        polling ||
        g == null ||
        !['waiting', 'playing'].contains(g['state']))
      return;
    polling = true;
    try {
      final fresh = await request('/games/${g["id"]}');
      if (mounted && stamp == epoch && !working && newer(fresh)) {
        receive(fresh);
        live.follow(game);
      }
    } catch (e) {
      if (mounted && stamp == epoch) {
        if (accessToken == null) {
          clearSession();
        } else {
          setState(() => error = e.toString());
        }
      }
    } finally {
      polling = false;
    }
  }

  Future<void> update(String path, Map<String, dynamic> body) async {
    if (working) return;
    final stamp = ++epoch;
    setState(() {
      working = true;
      error = '';
    });
    try {
      final data = await request(path, body: body);
      if (mounted && epoch == stamp)
        setState(() {
          game = data;
          live.follow(game);
          selected = '';
        });
    } catch (e) {
      if (mounted && epoch == stamp) {
        if (accessToken == null) {
          clearSession();
        } else {
          setState(() => error = e.toString());
        }
      }
    } finally {
      if (mounted && epoch == stamp) {
        setState(() => working = false);
        final pending = deferred;
        deferred = null;
        if (pending != null &&
            newer(pending) &&
            (pending['version'] > game!['version'] ||
                pending['state'] != game!['state']))
          receive(pending);
        if (error.isNotEmpty) refreshGame();
      }
    }
  }

  Future<void> account() async {
    final user = await showDialog<int>(
      context: context,
      builder: (_) => const AccountForm(),
    );
    if (mounted && user != null) {
      epoch++;
      setState(() => uid = user);
      await loadProfile();
    }
  }

  Future<void> start({bool join = false}) async {
    if (uid == null) {
      await account();
      return;
    }
    if (join && code.text.trim().isEmpty) {
      setState(() => error = 'Enter an invitation code.');
      return;
    }
    if (controls.isEmpty) {
      await loadControls();
      if (!mounted || controls.isEmpty) return;
    }
    await update('/games', {
      'mode': mode,
      'timeControl': control,
      'rated': rated,
      'guest': mode == 'local' ? guest.text : 'Guest',
      'code': join ? code.text.trim() : '',
    });
  }

  Future<void> tapSquare(String sq) async {
    final g = game;
    if (g == null || working || g['state'] != 'playing') return;
    if (g['mode'] != 'local' &&
        (g['fen'] as String).split(' ')[1] != (g['myWhite'] ? 'w' : 'b'))
      return;
    final legal = List<String>.from(g['legal']);
    final candidates = legal
        .where((m) => m.startsWith('$selected$sq') && selected.isNotEmpty)
        .toList();
    if (candidates.isEmpty) {
      setState(() => selected = legal.any((m) => m.startsWith(sq)) ? sq : '');
      return;
    }
    String? move = candidates.first;
    if (candidates.length > 1) {
      move = await showDialog<String>(
        context: context,
        builder: (c) => SimpleDialog(
          title: Text(context.tr('Promote pawn')),
          children: [
            for (final m in candidates)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(c, m),
                child: Text(
                  context.tr(
                    {
                      'q': 'Queen',
                      'r': 'Rook',
                      'b': 'Bishop',
                      'n': 'Knight',
                    }[m[4]]!,
                  ),
                ),
              ),
          ],
        ),
      );
    }
    if (move != null &&
        mounted &&
        game?['id'] == g['id'] &&
        game?['version'] == g['version']) {
      await update('/games/${g["id"]}/moves', {
        'uci': move,
        'expectedPly': g['moves'].length,
        'expectedVersion': g['version'],
        'commandId': List.generate(
          16,
          (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'),
        ).join(),
      });
    }
  }

  Future<void> leave() async {
    final g = game!;
    final waiting = g['state'] == 'waiting';
    if (g['mode'] == 'local') {
      final outcome = await showDialog<String>(
        context: context,
        builder: (c) => SimpleDialog(
          title: Text(context.tr('End shared game')),
          children: [
            for (final entry in {
              'white-resigns': 'White resigns',
              'black-resigns': 'Black resigns',
              'draw': 'Both players agree to a draw',
            }.entries)
              SimpleDialogOption(
                onPressed: () => Navigator.pop(c, entry.key),
                child: Text(context.tr(entry.value)),
              ),
            SimpleDialogOption(
              onPressed: () => Navigator.pop(c),
              child: Text(context.tr('Keep playing')),
            ),
          ],
        ),
      );
      if (mounted && outcome != null && game?['id'] == g['id'])
        await update('/games/${g["id"]}/local-finish', {'outcome': outcome});
      return;
    }
    final ok = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: Text(
          context.tr(
            waiting ? 'Cancel search or invitation?' : 'Resign this game?',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: Text(context.tr('Keep playing')),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(c, true),
            child: Text(context.tr('Confirm')),
          ),
        ],
      ),
    );
    if (ok == true &&
        mounted &&
        game?['id'] == g['id'] &&
        game?['state'] == g['state']) {
      await update('/games/${g["id"]}/leave', {'cancelOnly': waiting});
    }
  }

  Widget player(String who, bool dark) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 10),
    child: Row(
      children: [
        CircleAvatar(
          radius: 15,
          backgroundColor: dark ? pine : cream,
          child: Image.asset(
            'assets/pieces/${dark ? "w" : "b"}N.png',
            height: 22,
          ),
        ),
        const SizedBox(width: 9),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                who,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              if (game?['material'] != null)
                Captures(material: game!['material'], black: dark),
            ],
          ),
        ),
        Text(
          context.tr(dark ? 'Black' : 'White'),
          style: const TextStyle(color: Color(0xff516c61)),
        ),
        if (game?['whiteMs'] != null) PlayerClock(snapshot: game!, black: dark),
      ],
    ),
  );

  Widget boardPanel() {
    final g = game,
        moves = g == null
            ? studyMoves.take(step).toList()
            : List<String>.from(g['moves']);
    final flipped = g != null && g['myWhite'] == false;
    final white = g?['white'] as String? ?? context.tr('White pieces'),
        black = g?['black'] as String? ?? context.tr('Black pieces');
    final targets = selected.isEmpty
        ? <String>{}
        : List<String>.from(g?['legal'] ?? [])
              .where((m) => m.startsWith(selected))
              .map((m) => m.substring(2, 4))
              .toSet();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        player(flipped ? white : black, !flipped),
        ChessBoard(
          fen: g?['fen'] ?? study[step],
          flipped: flipped,
          checkedKing: g?['checkedKing'] as String?,
          selected: selected,
          targets: targets,
          lastMove: moves.isEmpty ? '' : moves.last,
          onSquare: g == null ? null : tapSquare,
        ),
        player(flipped ? black : white, flipped),
        if (g == null)
          Row(
            textDirection: TextDirection.ltr,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Flexible(child: Text(context.tr('Ruy López · Opening preview'))),
              IconButton(
                tooltip: context.tr('Previous move'),
                onPressed: step == 0 ? null : () => setState(() => step--),
                icon: const Icon(Icons.chevron_left),
              ),
              IconButton(
                tooltip: context.tr('Next move'),
                onPressed: step == 5 ? null : () => setState(() => step++),
                icon: const Icon(Icons.chevron_right),
              ),
            ],
          ),
      ],
    );
  }

  Widget modes() {
    const labels = {
      'random': 'Random opponent',
      'friend': 'Challenge a friend',
      'ai': 'Sigma',
      'local': 'Shared board',
    };
    const details = {
      'random': 'Online matchmaking',
      'friend': 'Private invitation',
      'ai': 'Play the engine',
      'local': 'Two players on one device',
    };
    const icons = {
      'random': Icons.shuffle,
      'friend': Icons.people_outline,
      'ai': Icons.memory,
      'local': Icons.groups_outlined,
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          context.tr('New game'),
          style: TextStyle(fontSize: 29, fontFamily: 'serif', color: pine),
        ),
        const SizedBox(height: 18),
        for (final key in labels.keys)
          Padding(
            padding: const EdgeInsets.only(bottom: 9),
            child: Material(
              color: mode == key ? pine : Colors.white,
              borderRadius: BorderRadius.circular(14),
              child: ListTile(
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                  side: BorderSide(
                    color: mode == key ? pine : const Color(0xffd4dcd3),
                  ),
                ),
                onTap: () => setState(() {
                  mode = key;
                  rated = key == 'random';
                }),
                textColor: mode == key ? Colors.white : pine,
                iconColor: mode == key ? cream : pine,
                leading: Icon(icons[key]),
                title: Text(context.tr(labels[key]!)),
                subtitle: Text(
                  context.tr(details[key]!),
                  style: TextStyle(color: mode == key ? cream : Colors.black54),
                ),
                trailing: Icon(
                  mode == key
                      ? Icons.radio_button_checked
                      : Icons.radio_button_off,
                  size: 18,
                ),
              ),
            ),
          ),
        if (controls.isNotEmpty)
          DropdownButton<String>(
            isExpanded: true,
            value: control,
            items: [
              for (final item in controls)
                DropdownMenuItem(
                  value: item,
                  child: Text(
                    '${context.tr(item.startsWith('1')
                        ? 'Rapid'
                        : item.startsWith('2')
                        ? 'Bullet'
                        : 'Blitz')}  ·  $item',
                    textDirection: TextDirection.ltr,
                  ),
                ),
            ],
            onChanged: working
                ? null
                : (value) => setState(() => control = value!),
          ),
        if (connected && controls.isEmpty)
          TextButton(
            onPressed: loadControls,
            child: Text(context.tr('Reload clocks')),
          ),
        if (mode == 'local')
          TextField(
            controller: guest,
            maxLength: 60,
            decoration: InputDecoration(labelText: context.tr('Black player')),
          )
        else
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(context.tr('Rated')),
            value: rated,
            onChanged: (v) => setState(() => rated = v),
          ),
        const SizedBox(height: 7),
        FilledButton(
          onPressed: working ? null : () => start(),
          child: Text(
            context.tr(
              {
                'ai': 'Play Sigma',
                'local': 'Start shared game',
                'friend': 'Create invitation',
                'random': 'Find opponent',
              }[mode]!,
            ),
          ),
        ),
        if (mode == 'friend') ...[
          const SizedBox(height: 12),
          TextField(
            controller: code,
            textDirection: TextDirection.ltr,
            decoration: InputDecoration(
              labelText: context.tr('Invitation code'),
              suffixIcon: IconButton(
                tooltip: context.tr('Join game'),
                onPressed: working ? null : () => start(join: true),
                icon: const Icon(Icons.arrow_forward),
              ),
            ),
          ),
        ],
      ],
    );
  }

  Future<void> draw(String action) async {
    final g = game!;
    await update('/games/${g["id"]}/draw', {
      'action': action,
      'expectedVersion': g['version'],
    });
  }

  Widget gamePanel() {
    final g = game!;
    final waiting = g['state'] == 'waiting',
        ended = ['finished', 'cancelled'].contains(g['state']);
    final moves = List<String>.from(g['moves']);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          context.tr(
            waiting
                ? 'Waiting for opponent'
                : ended
                ? 'Game complete'
                : 'Match details',
          ),
          style: const TextStyle(
            fontSize: 28,
            fontFamily: 'serif',
            color: pine,
          ),
        ),
        const SizedBox(height: 12),
        Text(
          context.tr(
            waiting
                ? (g['code'] == null
                      ? 'Looking for another player…'
                      : 'Share this invitation code')
                : ended
                ? (g['result'] ?? 'Cancelled')
                : ((g['fen'] as String).split(' ')[1] == 'w'
                      ? 'White to move'
                      : 'Black to move'),
          ),
        ),
        Text(
          "${g['timeControl']}   ·   ${context.tr(g['rated'] ? 'Rated' : 'Unrated')}",
          textDirection: TextDirection.ltr,
        ),
        if (g['reason'] != null) Text(context.outcome(g['reason'])),
        if (g['code'] != null)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: SelectableText(g['code']),
            trailing: IconButton(
              tooltip: context.tr('Copy code'),
              onPressed: () =>
                  Clipboard.setData(ClipboardData(text: g['code'])),
              icon: const Icon(Icons.copy),
            ),
          ),
        if (ended && g['state'] == 'finished')
          OutlinedButton(
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(
                builder: (_) => ReplayPage(id: g['id'], flipped: !g['myWhite']),
              ),
            ),
            child: Text(context.tr('Review moves')),
          ),
        if (!ended && !waiting) ...[
          if (g['canClaim'] == true)
            OutlinedButton(
              onPressed: working ? null : () => draw('claim'),
              child: Text(context.tr('Claim draw')),
            ),
          if (['friend', 'random'].contains(g['mode']))
            if (g['drawBy'] == null)
              OutlinedButton(
                onPressed: working ? null : () => draw('offer'),
                child: Text(context.tr('Offer draw')),
              )
            else if (g['drawBy'] == (g['myWhite'] ? 'white' : 'black'))
              Text(context.tr('Draw offered'))
            else
              Wrap(
                children: [
                  TextButton(
                    onPressed: working ? null : () => draw('accept'),
                    child: Text(context.tr('Accept draw')),
                  ),
                  TextButton(
                    onPressed: working ? null : () => draw('decline'),
                    child: Text(context.tr('Decline')),
                  ),
                ],
              ),
        ],
        if (moves.isNotEmpty) MoveHistory(moves: moves),
        const SizedBox(height: 22),
        if (ended)
          FilledButton(
            onPressed: () async {
              setState(() => game = null);
              await loadProfile();
            },
            child: Text(context.tr('Back to play')),
          )
        else
          OutlinedButton(
            onPressed: working ? null : leave,
            child: Text(
              context.tr(
                waiting
                    ? 'Cancel'
                    : g['mode'] == 'local'
                    ? 'End game'
                    : 'Resign',
              ),
            ),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Column(
          children: [
            Container(
              color: pine,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
              child: Row(
                children: [
                  Image.asset('assets/pieces/wN.png', width: 33),
                  const SizedBox(width: 8),
                  const Expanded(
                    child: Text(
                      'Sigma Chess',
                      style: TextStyle(
                        fontFamily: 'serif',
                        color: Colors.white,
                        fontSize: 23,
                      ),
                    ),
                  ),
                  IconButton(
                    tooltip: context.arabic ? 'English' : 'العربية',
                    icon: const Icon(Icons.language, color: cream),
                    onPressed: () =>
                        widget.onLanguage(context.arabic ? 'en' : 'ar'),
                  ),
                  if (uid != null)
                    Flexible(
                      child: Text(
                        '$name · $rating',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: cream),
                      ),
                    ),
                  if (uid != null && game == null)
                    IconButton(
                      tooltip: context.tr('Ratings and history'),
                      color: cream,
                      icon: const Icon(Icons.history),
                      onPressed: () => Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (_) => HistoryPage(ratings: ratings),
                        ),
                      ),
                    ),
                  TextButton(
                    onPressed: uid == null ? account : signOut,
                    child: Text(
                      context.tr(uid == null ? 'Sign in' : 'Sign out'),
                      style: const TextStyle(color: cream),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: LayoutBuilder(
                builder: (context, c) {
                  final wide = c.maxWidth >= 760;
                  final panel = Container(
                    padding: const EdgeInsets.all(22),
                    decoration: BoxDecoration(
                      color: const Color(0xffefefe5),
                      borderRadius: BorderRadius.circular(18),
                    ),
                    child: Material(
                      type: MaterialType.transparency,
                      child: game == null ? modes() : gamePanel(),
                    ),
                  );
                  return SingleChildScrollView(
                    padding: EdgeInsets.symmetric(
                      horizontal: wide ? 36 : 16,
                      vertical: 22,
                    ),
                    child: Center(
                      child: ConstrainedBox(
                        constraints: const BoxConstraints(maxWidth: 1080),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              game == null
                                  ? context.tr('Play chess')
                                  : context.tr('Game room'),
                              style: TextStyle(
                                fontFamily: 'serif',
                                fontSize: wide ? 48 : 38,
                                color: pine,
                              ),
                            ),
                            if (error.isNotEmpty)
                              Text(
                                context.notice(error),
                                style: TextStyle(
                                  color: Theme.of(context).colorScheme.error,
                                ),
                              ),
                            if (working) const LinearProgressIndicator(),
                            if (wide)
                              Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Expanded(flex: 6, child: boardPanel()),
                                  const SizedBox(width: 30),
                                  Expanded(
                                    flex: 4,
                                    child: Padding(
                                      padding: const EdgeInsets.only(top: 14),
                                      child: panel,
                                    ),
                                  ),
                                ],
                              )
                            else ...[
                              if (game == null) panel,
                              boardPanel(),
                              if (game != null) panel,
                            ],
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
