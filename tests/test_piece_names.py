import chess

from chesstor.piece_names import piece_names


def _play(*sans: str, fen: str | None = None) -> chess.Board:
    b = chess.Board(fen) if fen else chess.Board()
    for s in sans:
        b.push_san(s)
    return b


def test_starting_position_uses_standard_names():
    n = piece_names(chess.Board())
    assert len(n) == 32
    assert n["a1"] == "White queen's rook"
    assert n["b1"] == "White queen's knight"
    assert n["c1"] == "White queen's bishop"
    assert n["d1"] == "White queen"
    assert n["e1"] == "White king"
    assert n["f1"] == "White king's bishop"
    assert n["g8"] == "Black king's knight"
    assert n["h8"] == "Black king's rook"
    assert n["e2"] == "White e-pawn"
    assert n["a7"] == "Black a-pawn"


def test_pieces_keep_their_name_when_they_move_and_captured_ones_disappear():
    n = piece_names(_play("e4", "d5", "exd5", "Nf6", "Nc3"))
    assert n["d5"] == "White e-pawn"            # the capturer keeps its name
    assert "Black d-pawn" not in n.values()     # the captured pawn is gone
    assert n["f6"] == "Black king's knight"
    assert n["c3"] == "White queen's knight"
    assert len(n) == 31


def test_castling_moves_king_and_rook():
    n = piece_names(_play("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O", "d6", "d4", "Bd7", "d5", "Qe7",
                          "a3", "O-O-O"))
    assert n["g1"] == "White king" and n["f1"] == "White king's rook"
    assert n["c8"] == "Black king" and n["d8"] == "Black queen's rook"


def test_en_passant_removes_the_right_pawn():
    n = piece_names(_play("e4", "a6", "e5", "d5", "exd6"))
    assert n["d6"] == "White e-pawn"
    assert "d5" not in n and "Black d-pawn" not in n.values()


def test_promotion_says_what_the_piece_was():
    b = _play("b4", "a5", "bxa5", "b6", "axb6", "Nc6", "b7", "Rb8", "bxc8=Q")
    assert piece_names(b)["c8"] == "White queen (promoted from the b-pawn)"


def test_unknown_history_falls_back_to_plain_names():
    n = piece_names(chess.Board("4k3/8/8/8/8/8/3N4/4K3 w - - 0 1"))
    assert n == {"e8": "Black king", "d2": "White knight", "e1": "White king"}
