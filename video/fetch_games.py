"""Fetch real OdysseyBot games via the Lichess API and turn them into board frames (SVG) for the video.

Player names are not used: the video shows "OdysseyBot" and an anonymous label for the opponent.
"""
import json
import os
import pathlib

import chess
import chess.pgn
import chess.svg
import io
import requests

OUT = pathlib.Path(__file__).resolve().parent / "out" / "assets"
OUT.mkdir(parents=True, exist_ok=True)

GAMES = {
    # Live layer, bot vs bot: OdysseyBot played adaptive against a 1523-rated bot.
    "bot": "kRllRRaO",
    # Live layer, human: player 1 came back and drew this 108-ply game.
    "human": "65fGJE6x",
}
COLORS = {"square light": "#EEEED2", "square dark": "#769656",
          "square light lastmove": "#F6F669", "square dark lastmove": "#BACA2B"}

headers = {"User-Agent": "OdysseyBot/0.1", "Authorization": "Bearer " + os.environ["LICHESS_BOT_TOKEN"]}
summary = {}
for key, game_id in GAMES.items():
    r = requests.get(f"https://lichess.org/game/export/{game_id}", params={"clocks": "false", "evals": "false"},
                     headers=headers, timeout=30)
    r.raise_for_status()
    game = chess.pgn.read_game(io.StringIO(r.text))
    board = game.board()
    frames = [chess.svg.board(board, size=720, coordinates=False, colors=COLORS)]
    for move in game.mainline_moves():
        board.push(move)
        frames.append(chess.svg.board(board, size=720, coordinates=False, colors=COLORS, lastmove=move))
    (OUT / f"game_{key}.json").write_text(json.dumps(frames), encoding="utf-8")
    summary[key] = {"id": game_id, "plies": len(frames) - 1, "result": game.headers.get("Result"),
                    "termination": game.headers.get("Termination")}
    print(key, summary[key])
(OUT / "games_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
