import 'package:material_ui/material_ui.dart';

import 'strings.dart';

class IntendedClaim extends StatelessWidget {
  const IntendedClaim({super.key, required this.moves, required this.onClaim});
  final List<String> moves;
  final ValueChanged<String>? onClaim;

  @override
  Widget build(BuildContext context) => OutlinedButton(
    onPressed: onClaim == null
        ? null
        : () async {
            final selection = await showDialog<String>(
              context: context,
              builder: (c) => SimpleDialog(
                title: Text(context.tr('Choose the intended move')),
                children: [
                  for (final move in moves)
                    SimpleDialogOption(
                      onPressed: () => Navigator.pop(c, move),
                      child: Text(
                        '${move.substring(0, 2)} ${move.substring(2)}',
                        textDirection: TextDirection.ltr,
                      ),
                    ),
                ],
              ),
            );
            if (context.mounted && selection != null) onClaim?.call(selection);
          },
    child: Text(context.tr('Claim draw with a move')),
  );
}
