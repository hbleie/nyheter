"""Vercel serverless function behind /sport.json (see vercel.json)."""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sport import get_sport, parse_day, seconds_to_next_day, sport_day  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        day = parse_day(parse_qs(urlparse(self.path).query).get("day", [None])[0], sport_day())
        if day is None:
            self.send_response(400)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Invalid day")
            return
        data = get_sport(day)
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(200 if data["updated"] else 502)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        # Vercel's CDN keeps each day's fixtures (cached per ?day=) until the next
        # sport day starts at 06:00, so tvkampen is asked once a day per date
        if data["updated"]:
            self.send_header("Cache-Control", f"public, max-age=0, s-maxage={seconds_to_next_day()}")
        else:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
