import 'dart:convert';

import 'history_filters.dart';
import 'review_bar.dart';
import 'strings.dart';

import 'package:material_ui/material_ui.dart';

import 'config.dart';
import 'board.dart';

class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key, required this.ratings});
  final Map<String, dynamic> ratings;
  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  final games = <Map<String, dynamic>>[];
  int? next;
  Map<String, String> query = {};
  Map<String, dynamic>? profile, record;

  Future<void> edit() async {
    final selected = await showModalBottomSheet<Map<String, String>>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => HistoryFilters(initial: query),
    );
    if (!mounted || selected == null) return;
    reload(selected);
  }

  void reload(Map<String, String> values) {
    if (busy) return;
    query = values;
    games.clear();
    next = null;
    profile = null;
    record = null;
    load();
  }

  String error = '';
  bool busy = false;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final args = {...query, if (next != null) 'before': '$next'};
      final path = Uri(
        path: '/me/history',
        queryParameters: args.isEmpty ? null : args,
      );
      final response = await request(path.toString());
      if (!mounted) return;
      profile = response['profile'];
      record = response['record'];
      games.addAll(List<Map<String, dynamic>>.from(response['items']));
      next = response['next'];
    } catch (e) {
      error = e.toString();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(context.tr('My games')),
      actions: [
        IconButton(
          onPressed: busy ? null : edit,
          icon: const Icon(Icons.tune),
          tooltip: context.tr('Filter games'),
        ),
      ],
    ),
    body: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 720),
        child: ListView(
          padding: const EdgeInsets.all(18),
          children: [
            Text(
              context.tr('Ratings'),
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
            ),
            RatingsTable(widget.ratings),
            const Divider(height: 28),
            Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  context.tr('Game history'),
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                TextButton.icon(
                  onPressed: busy ? null : edit,
                  icon: const Icon(Icons.tune),
                  label: Text(context.tr('Filter games')),
                ),
              ],
            ),
            if (query.isNotEmpty)
              Wrap(
                spacing: 6,
                children: [
                  for (final e in query.entries)
                    InputChip(
                      label: Text(
                        e.key == 'opponent'
                            ? e.value
                            : context.tr(filters[e.key]!.$2[e.value]!),
                      ),
                      onDeleted: busy
                          ? null
                          : () => reload({...query}..remove(e.key)),
                    ),
                  TextButton(
                    onPressed: busy ? null : () => reload({}),
                    child: Text(context.tr('Clear filters')),
                  ),
                ],
              ),
            if (profile != null && record != null)
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      if (profile!['photo'] != null)
                        CircleAvatar(
                          backgroundImage: MemoryImage(
                            base64Decode(profile!['photo']),
                          ),
                        ),
                      Text(
                        "${profile!['username']} · ${profile!['country']}",
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      RatingsTable(profile!['ratings']),
                      const Divider(),
                      Text(
                        context.tr('Head to head'),
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      Text(context.tr('Your results across all pages')),
                      Row(
                        children: [
                          for (final entry in outcomesBySeat.entries)
                            Expanded(
                              child: Column(
                                children: [
                                  Text(
                                    '${record![entry.key]}',
                                    style: Theme.of(context)
                                        .textTheme
                                        .headlineSmall,
                                  ),
                                  Text(
                                    context.tr(entry.value),
                                    textAlign: TextAlign.center,
                                  ),
                                ],
                              ),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            if (!busy && games.isEmpty && error.isEmpty)
              Text(
                context.tr(
                  query.isEmpty
                      ? 'Finished games will appear here.'
                      : 'No matching games.',
                ),
              ),
            for (final game in games)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(
                  game['mode'] == 'ai' ? context.tr('Sigma') : game['opponent'],
                ),
                leading: game['outcome'] == null
                    ? null
                    : Tooltip(
                        message: context.tr(outcomesBySeat[game['outcome']]!),
                        child: Icon(switch (game['outcome']) {
                          'win' => Icons.check_circle_outline,
                          'draw' => Icons.drag_handle,
                          _ => Icons.cancel_outlined,
                        }),
                      ),

                subtitle: Text(
                  "${context.tr(game['category'])} · ${context.tr(game['color'] == 'white' ? 'White' : 'Black')} · ${context.outcome(game['end_reason'])}${game['rating_after'] == null ? '' : '\n${game['rating_before']} → ${game['rating_after']}'}",
                ),
                isThreeLine: game['rating_after'] != null,
                trailing: Text(
                  game['result'],
                  textDirection: TextDirection.ltr,
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                    builder: (_) => ReplayPage(
                      id: game['id'],
                      flipped: game['color'] == 'black',
                    ),
                  ),
                ),
              ),
            if (busy) const LinearProgressIndicator(),
            if (error.isNotEmpty) Text(context.notice(error)),
            if (!busy && (next != null || error.isNotEmpty))
              TextButton(
                onPressed: load,
                child: Text(context.tr(error.isEmpty ? 'More games' : 'Retry')),
              ),
          ],
        ),
      ),
    ),
  );
}

class ReplayPage extends StatefulWidget {
  const ReplayPage({super.key, required this.id, required this.flipped});
  final String id;
  final bool flipped;
  @override
  State<ReplayPage> createState() => _ReplayPageState();
}

class _ReplayPageState extends State<ReplayPage> {
  late bool flipped = widget.flipped;
  late var data = request('/games/${widget.id}/moves');
  int step = 0;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(context.tr('Review moves')),
      actions: [
        IconButton(
          tooltip: context.tr('Flip board'),
          icon: const Icon(Icons.swap_vert),
          onPressed: () => setState(() => flipped = !flipped),
        ),
      ],
    ),
    body: FutureBuilder<Map<String, dynamic>>(
      future: data,
      builder: (context, snap) {
        if (snap.hasError)
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(context.notice(snap.error.toString())),
                TextButton(
                  onPressed: () => setState(() {
                    data = request('/games/${widget.id}/moves');
                  }),
                  child: Text(context.tr('Retry')),
                ),
              ],
            ),
          );
        if (!snap.hasData)
          return const Center(child: CircularProgressIndicator());
        final rows = snap.data!['items'] as List;
        final item = step == 0 ? null : rows[step - 1];
        final uci = item?['uci'] as String?;
        return Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  ChessBoard(
                    fen: item?['fen'] ?? snap.data!['initialFen'],
                    flipped: flipped,
                    lastMove: uci ?? '',
                  ),
                  ReviewBar(
                    step: step,
                    count: rows.length,
                    seek: (value) => setState(() => step = value),
                    caption: uci == null
                        ? context.tr('Starting position')
                        : '${uci.substring(0, 2)} ${uci.substring(2)}  ·  ${item['san']}',
                  ),
                ],
              ),
            ),
          ),
        );
      },
    ),
  );
}
