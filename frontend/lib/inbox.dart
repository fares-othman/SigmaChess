import 'package:material_ui/material_ui.dart';

import 'board.dart';
import 'config.dart';
import 'strings.dart';

class SystemInbox extends StatefulWidget {
  const SystemInbox({super.key, required this.onCount, required this.onBack});
  final ValueChanged<int> onCount;
  final VoidCallback onBack;

  @override
  State<SystemInbox> createState() => _SystemInboxState();
}

class _SystemInboxState extends State<SystemInbox> {
  final items = <Map<String, dynamic>>[];
  bool busy = false, more = false, started = false;
  String error = '';

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load({bool older = false, Map<String, dynamic>? mark}) async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    try {
      final result = mark != null
          ? await request('/notifications/${mark["id"]}/read', body: {})
          : await request(
              older
                  ? '/notifications?before=${items.last["id"]}'
                  : '/notifications',
            );
      if (!mounted) return;
      if (mark != null) {
        mark['read_at'] = true;
      } else {
        final page = List<Map<String, dynamic>>.from(result['items']);
        if (!older) items.clear();
        items.addAll(page);
        more = result['more'] == true;
        started = true;
      }
      widget.onCount(result['unread'] as int);
    } catch (e) {
      if (mounted) {
        if (e is RequestFailure && e.status == 401) items.clear();
        error = e.toString();
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget card(Map<String, dynamic> item) {
    final date = DateTime.tryParse("${item['created_at']}Z")?.toLocal();
    final unread = item['read_at'] == null;
    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(14),
        color: const Color(0xfffffdf7),
        border: Border.all(color: unread ? accent : cream),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Image.asset(
            'assets/sigma.png',
            width: 30,
            excludeFromSemantics: true,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 16,
                  runSpacing: 4,
                  children: [
                    const Text(
                      'Sigma Chess',
                      style: TextStyle(color: pine, fontSize: 13),
                    ),
                    if (date != null)
                      Text(
                        MaterialLocalizations.of(context).formatShortDate(date),
                        style: const TextStyle(fontSize: 12),
                      ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  context.tr(item['title']),
                  style: TextStyle(
                    color: pine,
                    fontSize: 19,
                    fontWeight: unread ? FontWeight.bold : FontWeight.normal,
                  ),
                ),
                const SizedBox(height: 6),
                Text(context.tr(item['body'])),
                if (unread)
                  TextButton(
                    onPressed: busy ? null : () => load(mark: item),
                    child: Text(context.tr('Mark as read')),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      Row(
        children: [
          BackButton(onPressed: widget.onBack),
          Expanded(
            child: Text(
              context.tr('Messages'),
              style: const TextStyle(
                color: pine,
                fontFamily: 'serif',
                fontSize: 30,
              ),
            ),
          ),
          IconButton(
            tooltip: context.tr('Refresh'),
            icon: const Icon(Icons.refresh),
            onPressed: busy ? null : () => load(),
          ),
        ],
      ),
      const SizedBox(height: 14),
      if (busy) const LinearProgressIndicator(),
      if (error.isNotEmpty) Text(context.notice(error)),
      if (started && items.isEmpty && error.isEmpty)
        Text(context.tr('No messages yet.')),
      for (final item in items) card(item),
      if (more && items.isNotEmpty)
        OutlinedButton(
          onPressed: busy ? null : () => load(older: true),
          child: Text(context.tr('Older messages')),
        ),
    ],
  );
}
