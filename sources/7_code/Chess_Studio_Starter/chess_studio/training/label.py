"""Label a PGN with all legal replies: python -m training.label games.pgn stockfish labelled.csv"""
import csv
import sys
import chess.engine
import chess.pgn
from server.engine import position, move_features

def label(pgn, teacher, output):
    writer = csv.writer(output)
    writer.writerow('game ply material placement centre turn gain check promotion destination cp preferred'.split())
    game_id = 0
    while (game := chess.pgn.read_game(pgn)) is not None:
        board = game.board()
        for ply, played in enumerate(game.mainline_moves()):
            if ply >= 20 or board.is_game_over():
                break
            lines = teacher.analyse(board, chess.engine.Limit(depth=8), multipv=board.legal_moves.count())
            for i, line in enumerate(lines):
                move = line['pv'][0]
                features = move_features(board, move)
                board.push(move)
                score = line['score'].white().score(mate_score=2000)
                writer.writerow([game_id, ply, *position(board), *features, score, int(i == 0)])
                board.pop()
            board.push(played)
        game_id += 1

if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf-8-sig') as pgn, chess.engine.SimpleEngine.popen_uci(sys.argv[2]) as engine, open(sys.argv[3], 'w', newline='') as out:
        label(pgn, engine, out)
