import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from cropcare_core import (OPENROUTER_API_KEY, OPENROUTER_MODEL, weather_data, nearby_centres, disease_alerts, safe_float, openrouter_generate, parse_json_answer)

MAX_BODY_BYTES = 4 * 1024 * 1024
SYSTEM = (
    "You are CropCare AI, a cautious agricultural assistant for farmers in India. "
    "Give practical plain-language advice using metric units. Do not invent pesticide doses; "
    "follow product labels and recommend a local agriculture officer for serious outbreaks. "
    "Never claim certainty from a photo; clearly say when an identification is only a likely match."
)

class APIHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Keep serverless logs concise; Vercel captures exceptions and function logs.
        return

    def send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_payload(self):
        raw_length = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_length)
        except ValueError:
            raise ValueError("Invalid request length")
        if length <= 0:
            raise ValueError("Request body is empty")
        if length > MAX_BODY_BYTES:
            raise ValueError("Request is too large. Please use a smaller crop image (maximum 4 MB).")
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ValueError("Content-Type must be application/json")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("Invalid JSON request")

    def fail(self, error, status=502):
        self.send_json({"ok": False, "error": str(error)[:400]}, status=status)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.end_headers()

