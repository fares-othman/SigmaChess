import 'social.dart';
import 'claim.dart';
import 'chat.dart';
import 'inbox.dart';
import 'details.dart';
import 'password.dart';

import 'dart:convert';

import 'live_review.dart';
import 'review_bar.dart';
import 'navigation.dart';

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
  final review = LiveReview();
  Map<String, dynamic>? _game;
  Map<String, dynamic>? get game => _game;
  set game(Map<String, dynamic>? value) {
    review.bind(value?['id']);
    _game = value;
  }

  void reviewChanged() {
    setState(() => selected = '');
  }

  void seek(int target) {
    if (working || game == null) return;
    review.seek(target, List<String>.from(game!['moves']));
  }

  String name = 'Guest', selected = '', mode = 'ai', error = '';
  int rating = 1000, step = 5, epoch = 0;
  bool working = false, polling = false;
  Timer? timer;
  late final LiveGame live;
  Map<String, dynamic> ratings = {};
  int refreshTicks = 0;
  DateTime? challengeUntil;
  bool checkingChallenge = false;

  Future<void> recoverChallenge() async {
    if (checkingChallenge || working || uid == null || game != null) return;
    checkingChallenge = true;
    try {
      await loadProfile();
      if (game != null) challengeUntil = null;
    } finally {
      checkingChallenge = false;
    }
  }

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

  Section section = Section.play;
  bool setup = false;
  String? photo;
  int unreadNotifications = 0;
  String? upcoming;
  void navigate(Section next) {
    if (working || game != null) return;
    setState(() {
      if (next == Section.play && section == Section.play) setup = false;
      section = next;
      upcoming = null;
    });
  }

  void choose(String key) {
    setState(() {
      if (key != mode) rated = key == 'random';
      mode = key;
      setup = true;
      section = Section.play;
    });
  }

  int? uid;
  String control = '10+5';
  bool rated = false;
  List<String> controls = [];
  final guest = TextEditingController();
  final random = Random.secure();
  final code = TextEditingController();

  @override
  void initState() {
    super.initState();
    review.addListener(reviewChanged);
    live = LiveGame(receive);
    if (connected) {
      loadControls();
      timer = Timer.periodic(const Duration(seconds: 3), (_) {
        if (section != Section.friends &&
            challengeUntil?.isAfter(DateTime.now()) == true)
          recoverChallenge();
        if (!live.active || ++refreshTicks % 5 == 0) refreshGame();
      });
    }
  }

  @override
  void dispose() {
    live.close();
    review.dispose();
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
    challengeUntil = null;
    accessToken = null;
    code.clear();
    guest.clear();
    ratings = {};
    section = Section.play;
    upcoming = null;
    setup = false;
    epoch++;
    setState(() {
      uid = null;
      photo = null;
      unreadNotifications = 0;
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
          photo = profile['photo'];
          unreadNotifications = profile['unreadNotifications'] ?? 0;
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
    if (working || game != null) return;
    if (uid == null) {
      await account();
      return;
    }
    if (join && code.text.trim().isEmpty) {
      setState(() => error = 'Enter an invitation code.');
      return;
    }
    if (controls.isEmpty) {
      final stamp = epoch;
      setState(() => working = true);
      await loadControls();
      if (!mounted || stamp != epoch) return;
      setState(() => working = false);
      if (controls.isEmpty || game != null) return;
    }
    await update('/games', {
      'mode': mode,
      'timeControl': control,
      'rated': rated,
      'guest': mode == 'local'
          ? (guest.text.trim().isEmpty
                ? context.tr('Guest')
                : guest.text.trim())
          : 'Guest',
      'code': join ? code.text.trim() : '',
    });
  }

  Future<void> tapSquare(String sq) async {
    final g = game;
    if (g == null ||
        working ||
        review.browsing ||
        review.loading ||
        g['state'] != 'playing')
      return;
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
              if (!review.browsing && game?['material'] != null)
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
    final shown = review.ply ?? moves.length;
    final locked = review.browsing || review.loading;
    final flipped = g != null && g['myWhite'] == false;
    final white = g?['white'] as String? ?? context.tr('White pieces'),
        black = g?['state'] == 'waiting'
            ? context.tr('Opponent')
            : g?['black'] as String? ?? context.tr('Black pieces');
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
          fen: review.fen ?? g?['fen'] ?? study[step],
          flipped: flipped,
          checkedKing: review.browsing ? null : g?['checkedKing'] as String?,
          selected: selected,
          targets: targets,
          lastMove: shown == 0 ? '' : moves[shown - 1],
          onSquare: locked || g?['state'] != 'playing' ? null : tapSquare,
        ),
        player(flipped ? black : white, flipped),
        if (g != null && moves.isNotEmpty) ...[
          if (review.loading) const LinearProgressIndicator(),
          if (review.failed)
            Text(
              context.tr('Could not load moves. Try again.'),
              textAlign: TextAlign.center,
            ),
          ReviewBar(
            step: shown,
            count: moves.length,
            loading: review.loading || working,
            caption: shown == 0
                ? context.tr('Starting position')
                : '${moves[shown - 1].substring(0, 2)} ${moves[shown - 1].substring(2)}',
            seek: seek,
          ),
          if (locked)
            FilledButton.icon(
              onPressed: review.resume,
              icon: const Icon(Icons.skip_next),
              label: Text(
                context.tr(
                  g['state'] == 'playing'
                      ? 'Return to live game'
                      : 'Go to final position',
                ),
              ),
            ),
        ],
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

  Widget setupPanel() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            IconButton(
              tooltip: context.tr('Back to play'),
              icon: const Icon(Icons.arrow_back),
              onPressed: working ? null : () => navigate(Section.play),
            ),
            Expanded(
              child: Text(
                context.tr(modes[mode]!.$1),
                style: const TextStyle(
                  fontSize: 23,
                  fontFamily: 'serif',
                  color: pine,
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 14),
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
            enabled: !working,
            maxLength: 60,
            decoration: InputDecoration(
              labelText: context.tr('Black player'),
              hintText: context.tr('Guest'),
            ),
          )
        else
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(context.tr('Rated')),
            value: rated,
            onChanged: working ? null : (v) => setState(() => rated = v),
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
            enabled: !working,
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

  Future<void> draw(String action, {String? intended, Map? source}) async {
    final g = source ?? game!;
    if (game?['id'] != g['id'] || game?['version'] != g['version']) return;
    await update('/games/${g["id"]}/draw', {
      'action': action,
      if (intended != null) 'intendedMove': intended,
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
            review.browsing && !ended
                ? 'Reviewing moves · clocks are running'
                : waiting
                ? (g['code'] == null
                      ? 'Looking for another player…'
                      : 'Share this invitation code')
                : ended
                ? (g['result'] ?? 'Cancelled')
                : ((g['fen'] as String).split(' ')[1] == 'w'
                      ? 'White to move'
                      : 'Black to move'),
          ),
          textDirection: ended && g['result'] != null
              ? TextDirection.ltr
              : null,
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
        if (!ended && !waiting && !review.browsing && !review.loading) ...[
          if ((g['claimMoves'] as List?)?.isNotEmpty == true)
            IntendedClaim(
              moves: List<String>.from(g['claimMoves']),
              onClaim: working
                  ? null
                  : (move) => draw('claim', intended: move, source: g),
            ),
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
        if (g['state'] == 'playing' && ['friend', 'random'].contains(g['mode']))
          ExpansionTile(
            key: ValueKey('chat-${g["id"]}'),
            title: Text(context.tr('Game chat')),
            subtitle: Text(
              context.tr('Messages disappear when the game ends.'),
            ),
            children: [
              SizedBox(
                height: 320,
                child: ChatThread(
                  path: '/games/${g["id"]}/chat',
                  temporary: true,
                ),
              ),
            ],
          ),
        if (moves.isNotEmpty)
          MoveHistory(
            moves: moves,
            highlight: review.ply,
            onPick: working || review.loading ? null : seek,
          ),
        const SizedBox(height: 22),
        if (ended)
          FilledButton(
            onPressed: () async {
              setState(() {
                game = null;
                section = Section.play;
                setup = false;
                upcoming = null;
              });
              await loadProfile();
            },
            child: Text(context.tr('Back to play')),
          )
        else
          OutlinedButton(
            onPressed: working || review.browsing || review.loading
                ? null
                : leave,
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

  void history() {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => HistoryPage(ratings: ratings)),
    );
  }

  Widget sectionPage() {
    final tr = context.tr;
    final password = upcoming == 'Change password' && uid != null;
    final details = upcoming == 'Account details' && uid != null;
    final messages = upcoming == 'Messages' && uid != null;
    if (section == Section.puzzles ||
        (upcoming != null && !messages && !details && !password)) {
      return Soon(
        upcoming ?? section.label,
        upcoming == null
            ? section.icon
            : upcoming == 'Themes'
            ? Icons.palette_outlined
            : Icons.star_outline,
        () => navigate(Section.play),
      );
    }
    if (section == Section.friends) {
      return Column(
        children: [
          const Icon(Icons.people_outline, size: 70, color: pine),
          Text(
            tr('Use a private code to invite a friend or join their game.'),
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: () => choose('friend'),
            child: Text(
              tr(uid == null ? 'Challenge a friend' : 'Private invitation'),
            ),
          ),
          if (uid != null)
            FriendsPanel(
              clocks: controls,
              onMatch: recoverChallenge,
              onSent: () => challengeUntil = DateTime.now().add(
                const Duration(minutes: 5, seconds: 10),
              ),
            ),
        ],
      );
    }
    final menu = Column(
      children: [
        if (uid != null) ...[
          ListTile(
            leading: const Icon(Icons.manage_accounts_outlined),
            title: Text(tr('Account details')),
            selected: details,
            selectedTileColor: cream,
            onTap: () => setState(() => upcoming = 'Account details'),
          ),
          ListTile(
            leading: const Icon(Icons.key),
            title: Text(tr('Change password')),
            selected: password,
            selectedTileColor: cream,
            onTap: () => setState(() => upcoming = 'Change password'),
          ),
          ListTile(
            leading: const Icon(Icons.mail_outline),
            title: Text(tr('Messages')),
            selected: messages,
            selectedTileColor: cream,
            trailing: unreadNotifications > 0
                ? Text('$unreadNotifications')
                : null,
            onTap: () => setState(() => upcoming = 'Messages'),
          ),
          ListTile(
            leading: photo == null
                ? const Icon(Icons.person_outline)
                : CircleAvatar(
                    backgroundImage: MemoryImage(base64Decode(photo!)),
                  ),
            title: Text(name),
            trailing: Text('$rating'),
          ),
          ListTile(
            leading: const Icon(Icons.history),
            title: Text(tr('Ratings and history')),
            onTap: history,
          ),
        ],
        ListTile(
          leading: const Icon(Icons.language),
          title: Text(tr('Language')),
          trailing: Text(context.arabic ? 'English' : 'العربية'),
          onTap: () => widget.onLanguage(context.arabic ? 'en' : 'ar'),
        ),
        for (final item in [
          ('Themes', Icons.palette_outlined),
          ('Subscription', Icons.star_outline),
        ])
          ListTile(
            leading: Icon(item.$2),
            title: Text(tr(item.$1)),
            trailing: Text(tr('Coming soon')),
            onTap: () => setState(() => upcoming = item.$1),
          ),
        ListTile(
          leading: Icon(uid == null ? Icons.login : Icons.logout),
          title: Text(tr(uid == null ? 'Sign in' : 'Sign out')),
          onTap: uid == null ? account : signOut,
        ),
      ],
    );
    if (!messages && !details && !password) return menu;
    final inbox = password
        ? ChangePassword(
            onExpired: clearSession,
            key: ValueKey(uid),
            onBack: () => navigate(Section.menu),
            onChanged: () {
              clearSession();
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(content: Text(tr('Password changed. Sign in again.'))),
              );
            },
          )
        : details
        ? AccountDetails(
            key: ValueKey(uid),
            onBack: () => navigate(Section.menu),
            onSaved: () {
              navigate(Section.menu);
              loadProfile();
              ScaffoldMessenger.of(context)
                  .showSnackBar(SnackBar(content: Text(tr('Changes saved.'))));
            },
          )
        : SystemInbox(
            key: ValueKey(uid),
            onBack: () => navigate(Section.menu),
            onCount: (count) => setState(() => unreadNotifications = count),
          );
    if (MediaQuery.sizeOf(context).width < 900 ||
        MediaQuery.textScalerOf(context).scale(14) > 18)
      return inbox;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(width: 270, child: menu),
        const SizedBox(width: 28),
        Expanded(child: inbox),
      ],
    );
  }

  Widget matchLayout(bool wide) {
    final panel = Material(
      color: const Color(0xffefefe5),
      borderRadius: BorderRadius.circular(18),
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: game == null ? setupPanel() : gamePanel(),
      ),
    );
    if (!wide)
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (game == null) panel,
          boardPanel(),
          if (game != null) panel,
        ],
      );
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          flex: 6,
          child: Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: (MediaQuery.sizeOf(context).height - 355).clamp(
                  360.0,
                  640.0,
                ),
              ),
              child: boardPanel(),
            ),
          ),
        ),
        const SizedBox(width: 30),
        Expanded(flex: 4, child: panel),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final wide =
        size.width >= 900 && MediaQuery.textScalerOf(context).scale(14) <= 18;
    final tabs = game == null
        ? SectionTabs(current: section, select: navigate, wide: wide)
        : null;
    final detailsOpen =
        upcoming == 'Account details' || upcoming == 'Change password';
    final home = game == null && section == Section.play && !setup;
    final match = game != null || (section == Section.play && setup);
    final title = game != null
        ? 'Game room'
        : home
        ? 'Play chess'
        : match
        ? 'New game'
        : section.label;
    return PopScope(
      canPop: home || game != null,
      onPopInvokedWithResult: (popped, result) {
        if (!popped && !working) {
          if (upcoming != null) {
            setState(() => upcoming = null);
          } else {
            navigate(Section.play);
          }
        }
      },
      child: Scaffold(
        bottomNavigationBar: wide ? null : tabs,
        body: SafeArea(
          child: Column(
            children: [
              ColoredBox(
                color: pine,
                child: Padding(
                  padding: EdgeInsets.symmetric(
                    horizontal: wide ? 28 : 10,
                    vertical: 8,
                  ),
                  child: Row(
                    children: [
                      Image.asset(
                        'assets/sigma.png',
                        width: 36,
                        excludeFromSemantics: true,
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Align(
                          alignment: AlignmentDirectional.centerStart,
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            child: const Text(
                              'Sigma Chess',
                              style: TextStyle(
                                color: cream,
                                fontFamily: 'serif',
                                fontSize: 22,
                              ),
                            ),
                          ),
                        ),
                      ),
                      if (wide && tabs != null) ...[
                        Expanded(
                          flex: 5,
                          child: FittedBox(fit: BoxFit.scaleDown, child: tabs),
                        ),
                        const Spacer(),
                      ],
                      IconButton(
                        tooltip: context.arabic ? 'English' : 'العربية',
                        icon: const Icon(Icons.language, color: cream),
                        onPressed: () =>
                            widget.onLanguage(context.arabic ? 'en' : 'ar'),
                      ),
                      if (uid == null && section != Section.menu)
                        TextButton(
                          onPressed: account,
                          child: Text(
                            context.tr('Sign in'),
                            style: const TextStyle(color: cream),
                          ),
                        )
                      else if (uid != null && game == null)
                        IconButton(
                          tooltip: context.tr('Ratings and history'),
                          color: cream,
                          icon: const Icon(Icons.history),
                          onPressed: history,
                        ),
                    ],
                  ),
                ),
              ),
              Expanded(
                child: SingleChildScrollView(
                  key: ValueKey(
                    game != null
                        ? 'match'
                        : setup && section == Section.play
                        ? 'setup'
                        : upcoming ?? section.label,
                  ),
                  padding: EdgeInsets.symmetric(
                    horizontal: wide ? 36 : 16,
                    vertical: 20,
                  ),
                  child: Center(
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        maxWidth:
                            wide &&
                                (match ||
                                    home ||
                                    detailsOpen ||
                                    upcoming == 'Messages')
                            ? 1080
                            : 580,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if ((!home || wide) &&
                                  section != Section.puzzles &&
                                  upcoming == null ||
                              game != null)
                            Padding(
                              padding: const EdgeInsets.only(bottom: 18),
                              child: Text(
                                context.tr(title),
                                style: TextStyle(
                                  fontFamily: 'serif',
                                  fontSize: wide ? 42 : 30,
                                  color: pine,
                                ),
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
                          if (home)
                            PlayChooser(onPick: choose, wide: wide)
                          else if (match)
                            matchLayout(wide)
                          else
                            sectionPage(),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
