import 'package:material_ui/material_ui.dart';

import 'board.dart';

class Captures extends StatelessWidget {
  final Map<String, dynamic> material;
  final bool black;
  const Captures({super.key, required this.material, required this.black});
  @override
  Widget build(BuildContext context) {
    final pieces = List<String>.from(material[black ? 'black' : 'white']);
    final diff = (material['whiteAdvantage'] as int) * (black ? -1 : 1);
    return Semantics(
      label: "Captured ${pieces.join(' ')}${diff > 0 ? ' plus $diff' : ''}",
      child: Align(
        alignment: Alignment.centerLeft,
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final p in pieces)
                Image.asset(
                  "assets/pieces/${black ? 'w' : 'b'}$p.png",
                  width: 17,
                  height: 17,
                ),
              if (diff > 0)
                Text(
                  ' +$diff',
                  style: const TextStyle(
                    color: pine,
                    fontWeight: FontWeight.bold,
                    fontSize: 12,
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
