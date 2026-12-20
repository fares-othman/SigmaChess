import 'package:material_ui/material_ui.dart';

import 'strings.dart';

const gameTypes = {
  'random': 'Random opponent',
  'friend': 'Friends',
  'local': 'Shared board',
  'ai': 'Sigma',
};
const outcomesBySeat = {'win': 'Wins', 'draw': 'Draws', 'loss': 'Losses'};
const filters = {
  'speed': ('Speed', {'Rapid': 'Rapid', 'Blitz': 'Blitz', 'Bullet': 'Bullet'}),
  'mode': ('Game type', gameTypes),
  'rated': ('Rating status', {'true': 'Rated', 'false': 'Unrated'}),
  'outcome': ('Result', outcomesBySeat),
};

class HistoryFilters extends StatefulWidget {
  const HistoryFilters({super.key, required this.initial});
  final Map<String, String> initial;
  @override
  State<HistoryFilters> createState() => _HistoryFiltersState();
}

class _HistoryFiltersState extends State<HistoryFilters> {
  late final values = {...widget.initial};
  late final name = TextEditingController(text: values['opponent']);
  final form = GlobalKey<FormState>();
  @override
  void dispose() {
    name.dispose();
    super.dispose();
  }

  void apply() {
    if (!form.currentState!.validate()) return;
    values.remove('opponent');
    if (name.text.trim().isNotEmpty) values['opponent'] = name.text.trim();
    Navigator.pop(context, values);
  }

  @override
  Widget build(BuildContext context) => SafeArea(
    child: SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(
        20,
        16,
        20,
        MediaQuery.viewInsetsOf(context).bottom + 16,
      ),
      child: Form(
        key: form,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              context.tr('Filter games'),
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 14),
            TextFormField(
              key: const ValueKey('opponent'),
              controller: name,
              textDirection: TextDirection.ltr,
              autocorrect: false,
              decoration: InputDecoration(
                labelText: context.tr('Opponent username'),
                prefixIcon: const Icon(Icons.person_search_outlined),
              ),
              validator: (raw) {
                final s = raw?.trim() ?? '';
                return s.isEmpty || RegExp(r'^[A-Za-z0-9_]{3,32}$').hasMatch(s)
                    ? null
                    : context.tr('Check the username.');
              },
              onFieldSubmitted: (_) => apply(),
            ),
            for (final entry in filters.entries)
              DropdownButtonFormField<String>(
                key: ValueKey(entry.key),
                isExpanded: true,
                initialValue: values[entry.key] ?? '',
                decoration: InputDecoration(
                  labelText: context.tr(entry.value.$1),
                ),
                items: [
                  DropdownMenuItem(value: '', child: Text(context.tr('All'))),
                  for (final option in entry.value.$2.entries)
                    DropdownMenuItem(
                      value: option.key,
                      child: Text(context.tr(option.value)),
                    ),
                ],
                onChanged: (v) {
                  if (v == null || v.isEmpty) {
                    values.remove(entry.key);
                  } else {
                    values[entry.key] = v;
                  }
                },
              ),
            const SizedBox(height: 18),
            FilledButton(
              onPressed: apply,
              child: Text(context.tr('Apply filters')),
            ),
            TextButton(
              onPressed: () => Navigator.pop(context, <String, String>{}),
              child: Text(context.tr('Clear filters')),
            ),
          ],
        ),
      ),
    ),
  );
}

class RatingsTable extends StatelessWidget {
  const RatingsTable(this.ratings, {super.key});
  final Map<String, dynamic> ratings;
  @override
  Widget build(BuildContext context) => Table(
    defaultVerticalAlignment: TableCellVerticalAlignment.middle,
    children: [
      for (final row in ['Speed', 'Rapid', 'Blitz', 'Bullet'])
        TableRow(
          children: [
            for (final item in [
              context.tr(row),
              row == 'Speed' ? context.tr('Players') : '${ratings[row] ?? '—'}',
              row == 'Speed'
                  ? context.tr('Sigma')
                  : '${ratings['${row}_AI'] ?? '—'}',
            ])
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Text(
                  item,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontWeight: row == 'Speed'
                        ? FontWeight.bold
                        : FontWeight.normal,
                  ),
                ),
              ),
          ],
        ),
    ],
  );
}
