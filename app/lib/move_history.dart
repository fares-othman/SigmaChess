import 'strings.dart';

import 'package:material_ui/material_ui.dart';

class MoveHistory extends StatelessWidget {
  const MoveHistory({super.key, required this.moves});

  final List<String> moves;

  String _formatMove(BuildContext context, String uci) {
    final from = uci.substring(0, 2);
    final to = uci.substring(2, 4);
    if (uci.length == 4) return '$from $to';

    const promotions = {
      'q': 'Queen',
      'r': 'Rook',
      'b': 'Bishop',
      'n': 'Knight',
    };
    return '$from $to · ${context.tr(promotions[uci[4]]!)}';
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Divider(height: 32),
        Text(context.tr('Move history')),
        const SizedBox(height: 8),
        Table(
          textDirection: TextDirection.ltr,
          columnWidths: const {0: FixedColumnWidth(32)},
          children: [
            TableRow(
              children: [
                Text('#'),
                Text(context.tr('White')),
                Text(context.tr('Black')),
              ],
            ),
            for (int i = 0; i < moves.length; i += 2)
              TableRow(
                children: [
                  Text('${i ~/ 2 + 1}'),
                  Text(
                    _formatMove(context, moves[i]),
                    textDirection: TextDirection.ltr,
                  ),
                  Text(
                    i + 1 < moves.length
                        ? _formatMove(context, moves[i + 1])
                        : '',
                    textDirection: TextDirection.ltr,
                  ),
                ],
              ),
          ],
        ),
      ],
    );
  }
}
