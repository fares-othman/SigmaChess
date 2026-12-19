import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'chat.dart';
import 'config.dart';
import 'strings.dart';

class FriendsPanel extends StatefulWidget {
  const FriendsPanel({
    super.key,
    required this.clocks,
    required this.onMatch,
    required this.onSent,
  });
  final List<String> clocks;
  final VoidCallback onMatch, onSent;
  @override
  State<FriendsPanel> createState() => _FriendsPanelState();
}

class _FriendsPanelState extends State<FriendsPanel> {
  final search = TextEditingController();
  String query = '', error = '', notice = '';
  Map<String, dynamic> data = {};
  bool busy = false;
  int generation = 0;
  Timer? timer;
  bool fetching = false;
  @override
  void initState() {
    super.initState();
    refresh();
    timer = Timer.periodic(const Duration(seconds: 5), (_) {
      if (!busy && !fetching && ModalRoute.of(context)?.isCurrent == true)
        refresh();
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    search.dispose();
    super.dispose();
  }

  Future<void> refresh() async {
    final ticket = ++generation;
    fetching = true;
    try {
      final response = await request(
        query.isEmpty
            ? '/social'
            : '/social?q=${Uri.encodeQueryComponent(query)}',
      );
      if (!mounted || ticket != generation) return;
      setState(() {
        data = response;
        error = '';
      });
      if (response['playing'] == true) widget.onMatch();
    } catch (e) {
      if (mounted && ticket == generation) setState(() => error = e.toString());
    } finally {
      if (ticket == generation) fetching = false;
    }
  }

  Future<void> send(
    String path,
    Map<String, dynamic> body,
    String message,
  ) async {
    if (busy || !mounted) return;
    generation++;
    fetching = false;
    setState(() {
      busy = true;
      notice = error = '';
    });
    try {
      await request(path, body: body);
      if (!mounted) return;
      if (path.endsWith('/accept')) {
        widget.onMatch();
        return;
      }
      if (path == '/challenges') widget.onSent();
      notice = message;
      await refresh();
    } catch (e) {
      if (mounted) {
        notice = context.notice(e.toString());
        await refresh();
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> act(String user, String action) async {
    final tr = context.tr;
    final body = <String, dynamic>{'username': user, 'action': action};
    if (action == 'report') {
      final reason = await showDialog<String>(
        context: context,
        builder: (_) => ReportDialog(user),
      );
      if (reason == null) return;
      body['reason'] = reason;
    } else if (['block', 'remove', 'unblock'].contains(action)) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (c) => AlertDialog(
          title: Text('${tr(actions[action]!)} · $user'),
          content: action == 'block'
              ? Text(tr('This removes the friendship and cancels invitations.'))
              : null,
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(c),
              child: Text(tr('Cancel')),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(c, true),
              child: Text(tr('Confirm')),
            ),
          ],
        ),
      );
      if (ok != true) return;
    }
    await send(
      '/social',
      body,
      action == 'report' ? 'Report submitted.' : 'Updated.',
    );
  }

  Future<void> challenge(String name) async {
    final body = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => ChallengeDialog(name, widget.clocks),
    );
    if (body != null) await send('/challenges', body, 'Challenge sent.');
  }

  static const actions = {
    'request': 'Add friend',
    'accept': 'Accept',
    'decline': 'Decline',
    'cancel': 'Cancel request',
    'remove': 'Remove friend',
    'block': 'Block',
    'unblock': 'Unblock',
    'report': 'Report',
  };
  static const groups = {
    'matches': 'Search results',
    'incoming': 'Incoming requests',
    'outgoing': 'Sent requests',
    'friends': 'Friends',
    'blocked': 'Blocked players',
  };
  Widget person(String group, Map row) {
    final user = row['username'] as String;
    final options = switch (group) {
      'incoming' => ['accept', 'decline'],
      'outgoing' => ['cancel'],
      'matches' => ['request'],
      'blocked' => ['unblock'],
      _ => <String>[],
    };
    final tr = context.tr;
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    user,
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                ),
                if (group != 'blocked')
                  PopupMenuButton<String>(
                    enabled: !busy,
                    tooltip: tr('Player options'),
                    onSelected: (a) => act(user, a),
                    itemBuilder: (_) => [
                      for (final a in [
                        if (group == 'friends') 'remove',
                        'block',
                        'report',
                      ])
                        PopupMenuItem(value: a, child: Text(tr(actions[a]!))),
                    ],
                  ),
              ],
            ),
            if (row['country'] != null) Text(row['country']),
            Wrap(
              children: [
                if (group == 'friends')
                  TextButton.icon(
                    onPressed: busy || widget.clocks.isEmpty
                        ? null
                        : () => challenge(user),
                    icon: const Icon(Icons.bolt),
                    label: Text(tr('Challenge')),
                  ),
                if (group == 'friends')
                  TextButton.icon(
                    icon: const Icon(Icons.chat_bubble_outline),
                    label: Text(
                      tr('Message') +
                          ((row['unread'] ?? 0) > 0
                              ? " (${row['unread']})"
                              : ''),
                    ),
                    onPressed: busy
                        ? null
                        : () async {
                            final names = [
                              for (final f in data['friends'])
                                f['username'] as String,
                            ];
                            await Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) =>
                                    ChatPage(user: user, friends: names),
                              ),
                            );
                            if (mounted) await refresh();
                          },
                  ),
                for (final a in options)
                  TextButton(
                    onPressed: busy ? null : () => act(user, a),
                    child: Text(tr(actions[a]!)),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget invitation(Map row) {
    final tr = context.tr;
    final sent = row['sent'] == true;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              "${tr(sent ? 'Sent to' : 'From')} ${row['username']}",
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
            Text(
              "${row['timeControl']} · ${tr(row['rated'] ? 'Rated' : 'Unrated')} · ${row['remaining']} ${tr('sec left')}",
              textDirection: TextDirection.ltr,
            ),
            Wrap(
              children: [
                for (final a in sent ? ['cancel'] : ['accept', 'decline'])
                  TextButton(
                    onPressed: busy
                        ? null
                        : () => send(
                            '/challenges/${row['id']}/$a',
                            {},
                            'Updated.',
                          ),
                    child: Text(tr(a == 'cancel' ? 'Cancel' : actions[a]!)),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  void find() {
    if (busy) return;
    setState(() {
      query = search.text.trim();
      notice = '';
    });
    refresh();
  }

  @override
  Widget build(BuildContext context) {
    final tr = context.tr;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Divider(height: 32),
        TextField(
          controller: search,
          enabled: !busy,
          autocorrect: false,
          maxLength: 32,
          textInputAction: TextInputAction.search,
          onSubmitted: (_) => find(),
          decoration: InputDecoration(
            labelText: tr('Search by username'),
            counterText: '',
            suffixIcon: IconButton(
              tooltip: tr('Search'),
              onPressed: busy ? null : find,
              icon: const Icon(Icons.search),
            ),
          ),
        ),
        if (busy || fetching && data.isEmpty) const LinearProgressIndicator(),
        if (notice.isNotEmpty)
          Semantics(liveRegion: true, child: Text(tr(notice))),
        if (error.isNotEmpty) ...[
          Text(context.notice(error)),
          TextButton(onPressed: refresh, child: Text(tr('Retry'))),
        ],
        if ((data['challenges'] as List?)?.isNotEmpty == true) ...[
          Text(tr('Challenges'), style: Theme.of(context).textTheme.titleLarge),
          for (final row in data['challenges']) invitation(row),
        ],
        if (query.isNotEmpty &&
            !fetching &&
            data['matches']?.isEmpty == true &&
            !(data['friends'] as List? ?? []).any(
              (f) => f['username'].toString().toLowerCase().contains(
                query.toLowerCase(),
              ),
            ))
          Text(tr('No new players found.')),
        for (final group in groups.keys)
          if ((data[group] as List?)?.isNotEmpty == true) ...[
            const SizedBox(height: 14),
            Text(
              tr(groups[group]!),
              style: Theme.of(context).textTheme.titleMedium,
            ),
            for (final row in data[group])
              if (group != 'friends' ||
                  row['username'].toString().toLowerCase().contains(
                    query.toLowerCase(),
                  ))
                person(group, row),
          ],
      ],
    );
  }
}

class ReportDialog extends StatefulWidget {
  const ReportDialog(this.user, {super.key});
  final String user;
  @override
  State<ReportDialog> createState() => _ReportDialogState();
}

class _ReportDialogState extends State<ReportDialog> {
  String reason = '';
  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text("${context.tr('Report')} · ${widget.user}"),
    scrollable: true,
    content: TextField(
      maxLength: 500,
      maxLines: 3,
      onChanged: (s) => setState(() => reason = s.trim()),
      decoration: InputDecoration(labelText: context.tr('Reason')),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(context.tr('Cancel')),
      ),
      FilledButton(
        onPressed: reason.isEmpty ? null : () => Navigator.pop(context, reason),
        child: Text(context.tr('Submit report')),
      ),
    ],
  );
}

class ChallengeDialog extends StatefulWidget {
  const ChallengeDialog(this.name, this.clocks, {super.key});
  final String name;
  final List<String> clocks;
  @override
  State<ChallengeDialog> createState() => _ChallengeDialogState();
}

class _ChallengeDialogState extends State<ChallengeDialog> {
  late String time = widget.clocks.contains('10+5')
      ? '10+5'
      : widget.clocks.first;
  bool rated = false;
  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true,
    title: Text("${context.tr('Challenge')} · ${widget.name}"),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        DropdownButton<String>(
          value: time,
          isExpanded: true,
          items: [
            for (final item in widget.clocks)
              DropdownMenuItem(
                value: item,
                child: Text(item, textDirection: TextDirection.ltr),
              ),
          ],
          onChanged: (v) => setState(() => time = v!),
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          value: rated,
          title: Text(context.tr('Rated')),
          onChanged: (v) => setState(() => rated = v),
        ),
        Text(context.tr('Expires in 5 minutes. You play White.')),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: Text(context.tr('Cancel')),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, <String, dynamic>{
          'username': widget.name,
          'rated': rated,
          'timeControl': time,
        }),
        child: Text(context.tr('Send challenge')),
      ),
    ],
  );
}
