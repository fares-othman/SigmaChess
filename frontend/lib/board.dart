import 'strings.dart';

import 'package:material_ui/material_ui.dart';

const pine = Color(0xff173f35);
const paper = Color(0xfff8f6ef);
const mint = Color(0xff87a99a);
const cream = Color(0xffede3cb);
const accent = Color(0xffe5b55d);
const startFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w';
const study = [
  startFen,
  'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b',
  'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w',
  'rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b',
  'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w',
  'r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b',
];
const studyMoves = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5'];

class ChessBoard extends StatelessWidget {
  final String fen, selected, lastMove;
  final Set<String> targets;
  final String? checkedKing;
  final bool flipped;
  final ValueChanged<String>? onSquare;
  const ChessBoard({
    super.key,
    required this.fen,
    this.selected = '',
    this.lastMove = '',
    this.checkedKing,
    this.flipped = false,
    this.targets = const {},
    this.onSquare,
  });

  @override
  Widget build(BuildContext context) {
    final pieces = <String>[];
    for (final rank in fen.split(' ').first.split('/')) {
      for (final ch in rank.split('')) {
        final n = int.tryParse(ch);
        pieces.addAll(n == null ? [ch] : List.filled(n, ''));
      }
    }
    const piecesByLetter = {
      'P': 'Pawn',
      'K': 'King',
      'Q': 'Queen',
      'N': 'Knight',
      'B': 'Bishop',
      'R': 'Rook',
    };
    String description(String piece) => piece.isEmpty
        ? context.tr('empty')
        : "${context.tr(piece.toUpperCase() == piece ? 'White' : 'Black')} ${context.tr(piecesByLetter[piece.toUpperCase()]!)}";
    return Directionality(
      textDirection: TextDirection.ltr,
      child: AspectRatio(
        aspectRatio: 1,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: GridView.builder(
            physics: const NeverScrollableScrollPhysics(),
            padding: EdgeInsets.zero,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 8,
            ),
            itemCount: 64,
            itemBuilder: (context, i) {
              final index = flipped ? 63 - i : i;
              final row = index ~/ 8, col = index % 8;
              final file = String.fromCharCode(97 + col), rank = '${8 - row}';
              final square = '$file$rank', p = pieces[index];
              final light = (row + col).isEven;
              final marked =
                  lastMove.length >= 4 &&
                  (lastMove.substring(0, 2) == square ||
                      lastMove.substring(2, 4) == square);
              final label = TextStyle(
                fontSize: 9,
                fontWeight: FontWeight.w700,
                color: light ? pine : Colors.white,
              );
              return Semantics(
                button: onSquare != null,
                label: '$square ${description(p)}',
                child: GestureDetector(
                  onTap: onSquare == null ? null : () => onSquare!(square),
                  child: Container(
                    color: checkedKing == square
                        ? Colors.redAccent
                        : selected == square
                        ? accent
                        : marked
                        ? Color.lerp(light ? cream : mint, accent, .45)
                        : light
                        ? cream
                        : mint,
                    child: Stack(
                      children: [
                        if (p.isNotEmpty)
                          Positioned.fill(
                            child: Padding(
                              padding: const EdgeInsets.all(3),
                              child: Image.asset(
                                'assets/pieces/${p == p.toUpperCase() ? "w" : "b"}${p.toUpperCase()}.png',
                              ),
                            ),
                          ),
                        if (i % 8 == 0)
                          Positioned(
                            left: 2,
                            top: 0,
                            child: Text(rank, style: label),
                          ),
                        if (i ~/ 8 == 7)
                          Positioned(
                            right: 2,
                            bottom: 0,
                            child: Text(file, style: label),
                          ),
                        if (targets.contains(square))
                          Center(
                            child: Container(
                              width: 13,
                              height: 13,
                              decoration: const BoxDecoration(
                                color: pine,
                                shape: BoxShape.circle,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ),
    );
  }
}
