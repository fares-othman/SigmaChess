import chess

pieceValues = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000
}
pawnTable = [
    0,  0,  0,  0,  0,  0,  0,  0,
   50, 50, 50, 50,100, 50, 50, 50,
   10, 10, 20, 40, 90, 20, 10, 10,
    5,  5, 10, 35, 85, 10,  5,  5,
    0,  0,  0, 30, 80,  0,  0,  0,
    5,-5,-10,  0,  0, -10, -5,  5,
    5, 10, 10,-20,-20, 10, 10,  5,
    0,  0,  0,  0,  0,  0,  0,  0
]
knightTable = [
  -50,-40,-30,-30,-30,-30,-40,-50,
  -40,-20,  0, 10, 10,  0,-20,-40,
  -30,  5, 15, 25, 25, 15,  5,-30,
  -30, 10, 25, 40, 40, 25, 10,-30,
  -30, 10, 25, 40, 40, 25, 10,-30,
  -30,  5, 20, 25, 25, 20,  5,-30,
  -40,-20,  0, 10, 10,  0,-20,-40,
  -50,-40,-30,-30,-30,-30,-40,-50
]
bishopTable = [
  -20,-10,-10,-10,-10,-10,-10,-20,
  -10, 10,  5,  5,  5,  5, 10,-10,
  -10,  5, 15, 20, 20, 15,  5,-10,
  -10, 10, 20, 25, 25, 20, 10,-10,
  -10, 10, 20, 25, 25, 20, 10,-10,
  -10, 15, 20, 20, 20, 20, 15,-10,
  -10, 10,  5,  5,  5,  5,  10,-10,
  -20,-10,-10,-10,-10,-10,-10,-20
]
rookTable = [
    0,  0,  0,  5,  5,  0,  0,  0,
    5, 15, 15, 15, 15, 15, 15,  5,
   -5,  0,  5, 10, 10,  5,  0, -5,
   -5,  0,  5, 10, 10,  5,  0, -5,
   -5,  0,  5, 10, 10,  5,  0, -5,
   -5,  0,  5, 10, 10,  5,  0, -5,
   -5,  0,  5, 10, 10,  5,  0, -5,
    0,  0,  0, 10, 10,  0,  0,  0
]
queenTable = [
  -20,-10,-10, -5, -5,-10,-10,-20,
  -10,  0,  5,  5,  5,  5,  0,-10,
  -10,  5, 10, 10, 10, 10,  5,-10,
   -5,  5, 10, 15, 15, 10,  5, -5,
   -5,  5, 10, 15, 15, 10,  5, -5,
  -10,  5, 10, 10, 10, 10,  5,-10,
  -10,  0,  5,  5,  5,  5,  0,-10,
  -20,-10,-10, -5, -5,-10,-10,-20
]
kingTable = [
  -40,-50,-50,-60,-60,-50,-50,-40,
  -40,-50,-50,-60,-60,-50,-50,-40,
  -40,-50,-50,-60,-60,-50,-50,-40,
  -40,-50,-50,-60,-60,-50,-50,-40,
  -30,-40,-40,-50,-50,-40,-40,-30,
  -20,-30,-30,-30,-30,-30,-30,-20,
   25, 25,  0,  0,  0,  0, 25, 25,
   30, 45, 15,  0,  0, 15, 45, 30
]
pieceTable = {
    chess.PAWN: pawnTable,
    chess.KNIGHT: knightTable,
    chess.BISHOP: bishopTable,
    chess.ROOK: rookTable,
    chess.QUEEN: queenTable,
    chess.KING: kingTable
}

def getPieceSquareValue(piece, square, colour):
    table = pieceTable[piece]
    i = (square ^ 56) if colour == chess.WHITE else square
    return table[i]

def evaluateBoard(board):
    if board.is_checkmate():
        return -9999999 if board.turn == chess.WHITE else 9999999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    score = 0
    for sq in board.piece_map():
        piece = board.piece_at(sq)
        val = pieceValues[piece.piece_type] + getPieceSquareValue(piece.piece_type, sq, piece.color)
        score += val if piece.color == chess.WHITE else -val
    return score

class AI:
    def __init__(self, depth = 4):
        self.depth = depth
        self.minimaxNodes = 0
        self.alphaBetaNodes = 0
        self.bestMove = None
        self.alternativeMoves = []
    def resetState(self):
        self.minimaxNodes = 0
        self.alphaBetaNodes = 0
        self.bestMove = None
        self.alternativeMoves = []
    def minimax (self, board, depth, maximizing):
        self.minimaxNodes += 1
        if depth == 0 or board.is_game_over():
            return evaluateBoard(board)
        moves = list(board.legal_moves)
        if maximizing:
            best = -9999999
            for m in moves:
                board.push(m)
                best = max(best, self.minimax(board, depth - 1, not maximizing))
                board.pop()
            return best
        else:
            best = 9999999
            for m in moves:
                board.push(m)
                best = min(best, self.minimax(board, depth - 1, not maximizing))
                board.pop()
            return best
    def alphaBeta (self,board, depth, alpha, beta, maximizing):
        self.alphaBetaNodes += 1
        if depth == 0 or board.is_game_over():
             return evaluateBoard(board)
        moves = list(board.legal_moves)
        if maximizing:
            best = -9999999
            for m in moves:
                board.push(m)
                best = max(best, self.alphaBeta(board, depth - 1, alpha, beta, not maximizing))
                board.pop()
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        else:
            best = 9999999
            for m in moves:
                board.push(m)
                best = min(best, self.alphaBeta(board, depth - 1, alpha, beta, not maximizing))
                board.pop()
                beta = min(beta, best)
                if alpha >= beta:
                    break
            return best
    def getBestMove(self, board):
        self.resetState()
        isWhite = board.turn == chess.WHITE
        moves = list(board.legal_moves)
        if not moves:
            return None
        moveScores = []
        for move in moves:
            board.push(move)
            score = self.alphaBeta(board,self.depth-1,-9999999,9999999,not isWhite)
            board.pop()
            moveScores.append((move,score))
        moveScores.sort(key = lambda x: x[1], reverse = isWhite)
        self.bestMove = moveScores[0][0]
        self.alternativeMoves = moveScores[:4]
        alphaBetaCount = self.alphaBetaNodes
        self.minimax(board, self.depth, isWhite)
        self.alphaBetaNodes = alphaBetaCount
        return self.bestMove
