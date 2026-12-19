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
      final response = await request(
        next == null ? '/me/history' : '/me/history?before=$next',
      );
      if (!mounted) return;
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
    appBar: AppBar(title: Text(context.tr('My games'))),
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
            DataTable(
              columns: [
                for (final t in ['Speed', 'Players', 'Sigma'])
                  DataColumn(label: Text(context.tr(t))),
              ],
              columnSpacing: 18,
              horizontalMargin: 8,
              rows: [
                for (final k in ['Rapid', 'Blitz', 'Bullet'])
                  DataRow(
                    cells: [
                      DataCell(Text(context.tr(k))),
                      DataCell(Text('${widget.ratings[k] ?? '—'}')),
                      DataCell(Text('${widget.ratings['${k}_AI'] ?? '—'}')),
                    ],
                  ),
              ],
            ),
            const SizedBox(height: 22),
            Text(
              context.tr('Game history'),
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
            ),
            if (!busy && games.isEmpty && error.isEmpty)
              Text(context.tr('Finished games will appear here.')),
            for (final game in games)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(game['opponent']),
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
  late final data = request('/games/${widget.id}/moves');
  int step = 0;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(context.tr('Review moves'))),
    body: FutureBuilder<Map<String, dynamic>>(
      future: data,
      builder: (context, snap) {
        if (snap.hasError)
          return Center(child: Text(context.notice(snap.error.toString())));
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
                    flipped: widget.flipped,
                    lastMove: uci ?? '',
                  ),
                  Row(
                    textDirection: TextDirection.ltr,
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      IconButton(
                        onPressed: step > 0
                            ? () => setState(() => step--)
                            : null,
                        onLongPress: () => setState(() => step = 0),
                        tooltip: context.tr('Previous · hold for start'),
                        icon: const Icon(Icons.chevron_left),
                      ),
                      Text(
                        uci == null
                            ? context.tr('Starting position')
                            : '${uci.substring(0, 2)} ${uci.substring(2)}  ·  ${item['san']}',
                      ),
                      IconButton(
                        onPressed: step < rows.length
                            ? () => setState(() => step++)
                            : null,
                        onLongPress: () => setState(() => step = rows.length),
                        tooltip: context.tr('Next · hold for last'),
                        icon: const Icon(Icons.chevron_right),
                      ),
                    ],
                  ),
                  Text(
                    '$step / ${rows.length}',
                    textDirection: TextDirection.ltr,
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
