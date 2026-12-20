import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'config.dart';
import 'strings.dart';
import 'board.dart';

class ChatPage extends StatefulWidget {
  const ChatPage({super.key, required this.user, required this.friends});
  final String user;
  final List<String> friends;
  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  late String user = widget.user;
  String query = '';
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(user)),
    body: SafeArea(
      child: Row(
        children: [
          if (MediaQuery.sizeOf(context).width >= 850)
            SizedBox(
              width: 260,
              child: Column(
                children: [
                  Padding(
                    padding: const EdgeInsets.all(14),
                    child: TextField(
                      decoration: InputDecoration(
                        labelText: context.tr('Search by username'),
                      ),
                      onChanged: (v) =>
                          setState(() => query = v.toLowerCase().trim()),
                    ),
                  ),
                  Expanded(
                    child: ListView(
                      children: [
                        for (final name in widget.friends)
                          if (name.toLowerCase().contains(query))
                            ListTile(
                              selected: user == name,
                              selectedTileColor: cream,
                              title: Text(name),
                              onTap: () => setState(() => user = name),
                            ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          Expanded(
            child: ChatThread(key: ValueKey(user), path: '/messages/$user'),
          ),
        ],
      ),
    ),
  );
}

class ChatThread extends StatefulWidget {
  const ChatThread({super.key, required this.path, this.temporary = false});
  final bool temporary;
  final String path;
  @override
  State<ChatThread> createState() => _ChatThreadState();
}

class _ChatThreadState extends State<ChatThread> {
  final draft = TextEditingController();
  final scroll = ScrollController();
  final rows = <Map<String, dynamic>>[];
  Timer? timer;
  bool loading = false,
      sending = false,
      more = false,
      started = false,
      again = false,
      closed = false;
  String error = '', sendError = '';
  bool get active =>
      mounted &&
      ModalRoute.of(context)?.isCurrent == true &&
      (WidgetsBinding.instance.lifecycleState ?? AppLifecycleState.resumed) ==
          AppLifecycleState.resumed;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) refresh();
    });
    timer = Timer.periodic(const Duration(seconds: 3), (_) {
      if (active && !loading && !closed) refresh();
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    draft.dispose();
    scroll.dispose();
    super.dispose();
  }

  void failed(Object e, bool write) {
    if (e is RequestFailure && [401, 403, 404, 410].contains(e.status)) {
      rows.clear();
      closed = true;
      timer?.cancel();
      error = e.toString();
    } else if (write) {
      sendError = e.toString();
    } else {
      error = e.toString();
    }
  }

  Future<void> refresh({bool older = false}) async {
    if (closed) return;
    if (loading) {
      again = true;
      return;
    }
    loading = true;
    try {
      final page = older
          ? '?before=${rows.first['id']}'
          : rows.isEmpty
          ? ''
          : '?after=${rows.last['id']}';
      final result = await request(widget.path + page);
      if (!mounted || closed) return;
      final items = List<Map<String, dynamic>>.from(result['items']);
      if (older || rows.isEmpty) {
        more = result['more'] == true;
      } else if (result['more'] == true) {
        again = true;
      }
      if (older) {
        rows.insertAll(0, items);
      } else {
        rows.addAll(items);
      }
      final seen = Set<int>.from(result['seen'] ?? []);
      for (final r in rows) {
        if (seen.contains(r['id'])) r['read_at'] = true;
      }
      setState(() {
        started = true;
        error = '';
      });
      // Acknowledge only incoming rows actually loaded in this active conversation.
      if (active && !widget.temporary) {
        final unread = rows
            .where((r) => !r['mine'] && r['read_at'] == null)
            .take(40)
            .toList();
        if (unread.isNotEmpty) {
          await request(
            '${widget.path}/read',
            body: {
              'ids': [for (final r in unread) r['id']],
            },
          );
          for (final r in unread) {
            r['read_at'] = true;
          }
        }
      }
    } catch (e) {
      if (mounted) setState(() => failed(e, false));
    } finally {
      loading = false;
      if (mounted && again && !closed) {
        again = false;
        unawaited(refresh());
      }
    }
  }

  Future<void> submit() async {
    final body = draft.text.trim();
    if (sending || body.isEmpty || closed) return;
    setState(() {
      sending = true;
      sendError = '';
    });
    try {
      await request(widget.path, body: {'body': body});
      if (!mounted) return;
      draft.clear();
      if (scroll.hasClients) scroll.jumpTo(0);
      await refresh();
    } catch (e) {
      if (mounted) setState(() => failed(e, true));
    } finally {
      if (mounted) setState(() => sending = false);
    }
  }

  Widget bubble(Map row) {
    final mine = row['mine'] == true;
    final time = DateTime.tryParse("${row['sent_at']}Z")?.toLocal();
    return Align(
      alignment: mine
          ? AlignmentDirectional.centerEnd
          : AlignmentDirectional.centerStart,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.sizeOf(context).width * .72,
        ),
        decoration: BoxDecoration(
          color: mine ? pine : cream,
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              row['body'],
              style: TextStyle(color: mine ? Colors.white : pine, fontSize: 16),
            ),
            Text(
              [
                if (time != null) TimeOfDay.fromDateTime(time).format(context),
                if (mine && !widget.temporary)
                  context.tr(row['read_at'] == null ? 'Sent' : 'Read'),
              ].join(' · '),
              style: TextStyle(color: mine ? cream : pine, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      if (!started && error.isEmpty) const LinearProgressIndicator(),
      if (error.isNotEmpty) Text(context.notice(error)),
      if (started && rows.isEmpty && !closed)
        Text(context.tr('Start a conversation')),
      Expanded(
        child: ListView.builder(
          reverse: true,
          controller: scroll,
          padding: const EdgeInsets.all(12),
          itemCount: rows.length + (more && !closed ? 1 : 0),
          itemBuilder: (_, i) => i == rows.length
              ? TextButton(
                  onPressed: () {
                    if (!loading) refresh(older: true);
                  },
                  child: Text(context.tr('Older messages')),
                )
              : bubble(rows[rows.length - 1 - i]),
        ),
      ),
      if (sendError.isNotEmpty) Text(context.notice(sendError)),
      if (!closed)
        Padding(
          padding: const EdgeInsets.all(10),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  controller: draft,
                  readOnly: sending,
                  maxLength: 1000,
                  maxLines: 4,
                  minLines: 1,
                  decoration: InputDecoration(
                    hintText: context.tr('Message'),
                    border: const OutlineInputBorder(),
                    counterText: '',
                  ),
                ),
              ),
              IconButton.filled(
                tooltip: context.tr('Send'),
                onPressed: sending || !started ? null : submit,
                icon: const Icon(Icons.send),
              ),
            ],
          ),
        ),
    ],
  );
}
