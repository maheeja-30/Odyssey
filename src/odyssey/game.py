"""Play one game between two move pickers."""
from __future__ import annotations

from dataclasses import dataclass

import chess

from .players import MovePicker


@dataclass(frozen=True)
class GameRecord:
    result: str        # "1-0", "0-1" or "1/2-1/2"
    plies: int
    termination: str   # checkmate, stalemate, repetition, ..., or max_plies
    moves: tuple[str, ...]

    def score_for(self, color: chess.Color) -> float:
        if self.result == "1/2-1/2":
            return 0.5
        white_won = self.result == "1-0"
        return 1.0 if white_won == (color == chess.WHITE) else 0.0


def play_game(white: MovePicker, black: MovePicker, max_plies: int = 300) -> GameRecord:
    """Play to a natural end. Games reaching max_plies are adjudicated as draws."""
    board = chess.Board()
    moves: list[str] = []
    while not board.is_game_over(claim_draw=True):
        if len(moves) >= max_plies:
            return GameRecord("1/2-1/2", len(moves), "max_plies", tuple(moves))
        picker = white if board.turn == chess.WHITE else black
        move = picker.choose(board)
        if move not in board.legal_moves:
            raise ValueError(f"Illegal move {move.uci()} in {board.fen()}")
        moves.append(move.uci())
        board.push(move)
    outcome = board.outcome(claim_draw=True)
    return GameRecord(outcome.result(), len(moves), outcome.termination.name.lower(), tuple(moves))
