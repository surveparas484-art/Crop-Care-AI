from urllib.parse import urlparse, parse_qs
from ._common import APIHandler, disease_alerts

class handler(APIHandler):
    def do_GET(self):
        try:
            values = parse_qs(urlparse(self.path).query)
            state = values.get("state", [""])[0][:80]
            district = values.get("district", [""])[0][:80]
            self.send_json({"ok": True, "data": disease_alerts(state, district), "state": state, "district": district})
        except Exception as e: self.fail(e)
