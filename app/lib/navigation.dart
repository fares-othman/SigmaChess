import 'package:material_ui/material_ui.dart';

import 'board.dart';
import 'strings.dart';

enum Section {
  play('Play', Icons.play_arrow_rounded),
  puzzles('Puzzles', Icons.extension_outlined),
  friends('Friends', Icons.people_outline),
  menu('Menu', Icons.menu);

  const Section(this.label, this.icon);
  final String label;
  final IconData icon;
}

const modes = {
  'random': ('Random opponent', 'Online matchmaking', Icons.bolt_outlined),
  'friend': ('Challenge a friend', 'Private invitation', Icons.people_outline),
  'ai': ('Sigma', 'Play the engine', Icons.smart_toy_outlined),
  'local': (
    'Shared board',
    'Two players on one device',
    Icons.devices_outlined,
  ),
};

class SectionTabs extends StatelessWidget {
  const SectionTabs({
    super.key,
    required this.current,
    required this.select,
    required this.wide,
  });
  final Section current;
  final ValueChanged<Section> select;
  final bool wide;

  @override
  Widget build(BuildContext context) {
    if (!wide)
      return NavigationBar(
        height: 72,
        backgroundColor: paper,
        indicatorColor: pine,
        selectedIndex: current.index,
        onDestinationSelected: (i) => select(Section.values[i]),
        destinations: [
          for (final s in Section.values)
            NavigationDestination(
              icon: Icon(s.icon, color: pine),
              selectedIcon: Icon(s.icon, color: cream),
              label: context.tr(s.label),
            ),
        ],
      );
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (final s in Section.values)
          Semantics(
            selected: current == s,
            child: TextButton.icon(
              onPressed: () => select(s),
              style: TextButton.styleFrom(
                foregroundColor: cream,
                backgroundColor: current == s ? Colors.white12 : null,
              ),
              icon: Icon(s.icon, size: 18),
              label: Text(context.tr(s.label)),
            ),
          ),
      ],
    );
  }
}

class PlayChooser extends StatelessWidget {
  const PlayChooser({super.key, required this.onPick, required this.wide});
  final ValueChanged<String> onPick;
  final bool wide;
  @override
  Widget build(BuildContext context) {
    final tiles = [
      for (final entry in modes.entries)
        Material(
          color: const Color(0xfffffdf6),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: const BorderSide(color: Color(0xffd5dbce)),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: () => onPick(entry.key),
            child: Padding(
              padding: EdgeInsets.all(wide ? 20 : 14),
              child: Flex(
                direction: wide ? Axis.vertical : Axis.horizontal,
                crossAxisAlignment: wide
                    ? CrossAxisAlignment.start
                    : CrossAxisAlignment.center,
                children: [
                  DecoratedBox(
                    decoration: BoxDecoration(
                      color: entry.key == 'random'
                          ? cream
                          : const Color(0xffe6ecde),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Padding(
                      padding: const EdgeInsets.all(8),
                      child: Icon(entry.value.$3, color: pine),
                    ),
                  ),
                  const SizedBox(width: 12, height: 16),
                  if (wide) ...[
                    Text(
                      context.tr(entry.value.$1),
                      style: const TextStyle(
                        fontSize: 22,
                        color: pine,
                        fontFamily: 'serif',
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(context.tr(entry.value.$2)),
                    const SizedBox(height: 12),
                    const Align(
                      alignment: AlignmentDirectional.centerEnd,
                      child: Icon(Icons.arrow_forward, color: pine),
                    ),
                  ] else ...[
                    Expanded(
                      child: Text(
                        context.tr(entry.value.$1),
                        style: const TextStyle(
                          fontWeight: FontWeight.bold,
                          fontSize: 17,
                          color: pine,
                        ),
                      ),
                    ),
                    const Icon(Icons.chevron_right, color: pine),
                  ],
                ],
              ),
            ),
          ),
        ),
    ];
    final mark = Container(
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: pine,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Image.asset(
        'assets/sigma.png',
        height: wide ? 240 : 128,
        excludeFromSemantics: true,
      ),
    );
    if (!wide)
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          mark,
          for (final tile in tiles) ...[const SizedBox(height: 12), tile],
        ],
      );
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(flex: 3, child: mark),
          const SizedBox(width: 18),
          Expanded(
            flex: 6,
            child: Table(
              defaultVerticalAlignment:
                  TableCellVerticalAlignment.intrinsicHeight,
              columnWidths: const {1: FixedColumnWidth(16)},
              children: [
                TableRow(children: [tiles[0], const SizedBox(), tiles[1]]),
                const TableRow(
                  children: [SizedBox(height: 16), SizedBox(), SizedBox()],
                ),
                TableRow(children: [tiles[2], const SizedBox(), tiles[3]]),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class Soon extends StatelessWidget {
  const Soon(this.label, this.icon, this.back, {super.key});
  final String label;
  final IconData icon;
  final VoidCallback back;
  @override
  Widget build(BuildContext context) => Column(
    children: [
      const SizedBox(height: 48),
      Icon(icon, size: 64, color: pine),
      const SizedBox(height: 18),
      Text(
        context.tr(label),
        style: Theme.of(context).textTheme.headlineMedium,
      ),
      Text(context.tr('Coming soon')),
      const SizedBox(height: 26),
      FilledButton(onPressed: back, child: Text(context.tr('Back to play'))),
    ],
  );
}
