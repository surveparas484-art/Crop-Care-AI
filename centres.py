from urllib.parse import urlparse, parse_qs
from ._common import APIHandler, nearby_centres, safe_float

class handler(APIHandler):
    def do_GET(self):
        try:
            values = parse_qs(urlparse(self.path).query)
            lat = safe_float(values.get("lat", [None])[0])
            lon = safe_float(values.get("lon", [None])[0])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Latitude or longitude is out of range")
            self.send_json({"ok": True, "data": nearby_centres(lat, lon)})
        except ValueError as e: self.fail(e, 400)
        except Exception as e: self.fail(e)
