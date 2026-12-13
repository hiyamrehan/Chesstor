"""Plain-English names for the pieces on the board ("White king's knight", "Black e-pawn").

Standard chess terminology: back-rank pieces are named after the side of the board they start on
(queen's rook/knight/bishop on the a/b/c files, king's bishop/knight/rook on the f/g/h files) and pawns
after their starting file ("e-pawn"). A piece keeps its name as it moves, so the names are found by
replaying the confirmed move history from the start. Promoted pieces say what they were.
If the history does not start from the standard position (e.g. after a manual correction typed as a
FEN) the identities are unknown and plain names are used ("White knight").
"""
from __future__ import annotations

import chess

_SIDE = {0: "queen's", 1: "queen's", 2: "queen's", 5: "king's", 6: "king's", 7: "king's"}


def _colour(c: chess.Color) -> str:
    return "White" if c == chess.WHITE else "Black"


def plain_name(piece: chess.Piece) -> str:
    return f"{_colour(piece.color)} {chess.piece_name(piece.piece_type)}"


def start_name(square: chess.Square, piece: chess.Piece) -> str:
    """Name of a piece standing on its square in the standard starting position."""
    f = chess.square_file(square)
    if piece.piece_type == chess.PAWN:
        return f"{_colour(piece.color)} {chess.FILE_NAMES[f]}-pawn"
    if piece.piece_type in (chess.KING, chess.QUEEN):
        return plain_name(piece)
    return f"{_colour(piece.color)} {_SIDE[f]} {chess.piece_name(piece.piece_type)}"


def piece_names(board: chess.Board) -> dict[str, str]:
    """Square name -> piece name for every piece on `board` (uses board.move_stack)."""
    root = board.root()
    standard = root.board_fen() == chess.STARTING_BOARD_FEN
    names: dict[chess.Square, str] = {
        sq: start_name(sq, p) if standard else plain_name(p) for sq, p in root.piece_map().items()
    }
    b = root.copy(stack=False)
    for m in board.move_stack:
        name = names.pop(m.from_square, None)
        if b.is_en_passant(m):
            names.pop(m.to_square + (-8 if b.turn == chess.WHITE else 8), None)
        if b.is_castling(m):
            # python-chess encodes castling as king -> rook square (chess960) or king -> g/c file
            rank = chess.square_rank(m.from_square)
            kingside = chess.square_file(m.to_square) > chess.square_file(m.from_square)
            rook_from = chess.square(7 if kingside else 0, rank)
            rook_to = chess.square(5 if kingside else 3, rank)
            king_to = chess.square(6 if kingside else 2, rank)
            rook = names.pop(rook_from, None)
            if name is not None:
                names[king_to] = name
            if rook is not None:
                names[rook_to] = rook
        else:
            names.pop(m.to_square, None)                  # captured piece leaves the board
            if name is not None:
                if m.promotion:
                    was = name.split(" ", 1)[1] if " " in name else name
                    name = f"{_colour(b.turn)} {chess.piece_name(m.promotion)} (promoted from the {was})"
                names[m.to_square] = name
        b.push(m)
    out: dict[str, str] = {}
    for sq, p in board.piece_map().items():
        n = names.get(sq)
        # only trust a tracked name if it still describes the piece standing there
        if n is None or not n.startswith(_colour(p.color)) or (
                "promoted" not in n and chess.piece_name(p.piece_type) not in n
                and not (p.piece_type == chess.PAWN and n.endswith("-pawn"))):
            n = plain_name(p)
        out[chess.square_name(sq)] = n
    return out
