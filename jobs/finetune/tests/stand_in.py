"""A local stand-in for the knowledge base and the niche analyst.

The validators run in a subprocess, so they need a real address to call.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

from src.production import Assess, validators

ROOT = Path(__file__).resolve().parents[3]
TEXT = "A flashcard web app. Students find making lecture flashcards slow and frustrating"


def card(number: int) -> dict[str, Any]:
    return {
        "id": f"card_{number}",
        "name": f"Flashcard app {number}",
        "summary": TEXT,
        "source": "github" if number % 2 else "hackernews",
        "url": f"https://example.com/{number}",
        "fetched_at": "2026-11-01T00:00:00Z",
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: Any) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path.startswith("/cards/card_"):
            self.reply(200, card(int(self.path.rsplit("_", 1)[1])))
        elif self.path in ("/niches", "/gaps"):
            self.reply(200, [])
        else:
            self.reply(404, {})

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        results = [
            {
                "evidence_id": f"card_{n}#c0",
                "card_id": f"card_{n}",
                "quote": TEXT,
                "source": card(n)["source"],
                "url": card(n)["url"],
                "retrieved_at": card(n)["fetched_at"],
                "name": card(n)["name"],
            }
            for n in range(6)
        ]
        self.reply(200, {"results": results})

    def log_message(self, format: str, *args: Any) -> None:
        pass


@contextmanager
def stand_in() -> Iterator[tuple[str, Assess]]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield url, validators(ROOT / "services" / "validators", ROOT / "rubrics", url, url)
    finally:
        server.shutdown()
        server.server_close()
