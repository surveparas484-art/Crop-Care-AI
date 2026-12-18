import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).parent
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
USER_AGENT = "CropCareAI/1.0 (farmer assistant demo)"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "google/gemini-2.5-flash")


def fetch_json(url, *, method="GET", payload=None, headers=None, timeout=20):
    body = None
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        response_body = error.read().decode("utf-8", errors="replace")
        try:
            details = json.loads(response_body)
            message = details.get("error", {}).get("message") or response_body
        except json.JSONDecodeError:
            message = response_body
        raise RuntimeError("Upstream HTTP %s: %s" % (error.code, message[:500])) from error


def fetch_text(url, *, headers=None, timeout=20):
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml, */*"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def xml_value(item, tag):
    match = re.search(r"<(?:[a-zA-Z0-9_-]+:)?%s[^>]*>(.*?)</(?:[a-zA-Z0-9_-]+:)?%s>" % (tag, tag), item, re.S | re.I)
    if not match:
        return ""
    value = re.sub(r"<[^>]+>", "", match.group(1))
    return re.sub(r"\s+", " ", value).strip()


def xml_link(item):
    match = re.search(r"<link[^>]*>(.*?)</link>", item, re.S | re.I)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def openrouter_generate(prompt, *, system_instruction=None, image_data=None, mime_type="image/jpeg"):
    if not OPENROUTER_API_KEY:
        raise RuntimeError("Live AI is not configured")
    content = [{"type": "text", "text": prompt}]
    if image_data:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": "data:%s;base64,%s" % (mime_type, image_data)},
            }
        )
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": content})
    body = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 900,
    }
    result = fetch_json(
        "https://openrouter.ai/api/v1/chat/completions",
        method="POST",
        payload=body,
        headers={
            "Authorization": "Bearer " + OPENROUTER_API_KEY,
            "HTTP-Referer": "https://replit.com/",
            "X-Title": "CropCare AI",
        },
        timeout=60,
    )
    choices = result.get("choices", [])
    if not choices:
        raise RuntimeError("Live AI returned no answer")
    message = choices[0].get("message", {})
    answer = message.get("content", "")
    if isinstance(answer, list):
        answer = "\n".join(part.get("text", "") for part in answer if isinstance(part, dict))
    if not answer or not str(answer).strip():
        raise RuntimeError("Live AI returned an empty answer")
    return str(answer).strip()


def parse_json_answer(text):
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.S)
        if match:
            return json.loads(match.group(0))
        raise


def safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError("Latitude and longitude must be numbers")


def weather_data(lat, lon):
    query = urllib.parse.urlencode(
        {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
            "hourly": "precipitation_probability",
            "forecast_days": 1,
            "timezone": "auto",
        }
    )
    result = fetch_json("https://api.open-meteo.com/v1/forecast?" + query)
    current = result.get("current", {})
    probabilities = result.get("hourly", {}).get("precipitation_probability", [])
    return {
        "temperature": current.get("temperature_2m"),
        "humidity": current.get("relative_humidity_2m"),
        "rain": current.get("rain", current.get("precipitation", 0)),
        "rainChance": max(probabilities[:6]) if probabilities else 0,
        "wind": current.get("wind_speed_10m"),
        "weatherCode": current.get("weather_code"),
        "timezone": result.get("timezone"),
        "updatedAt": current.get("time"),
    }


def nearby_centres(lat, lon):
    query = """
[out:json][timeout:20];
(
  nwr(around:12000,%s,%s)["name"~"krishi|agri|agriculture|kisan|farmer|fertilizer|horticulture|कृषि|किसान",i];
  nwr(around:12000,%s,%s)["office"="government"]["name"];
  nwr(around:12000,%s,%s)["government"~"agriculture|agricultural|rural|farming",i]["name"];
);
out center tags;
""" % (lat, lon, lat, lon, lat, lon)
    query_params = urllib.parse.urlencode({"data": query})
    overpass_endpoints = (
        "https://overpass-api.de/api/interpreter?",
        "https://overpass.kumi.systems/api/interpreter?",
    )
    result = None
    last_error = None
    for endpoint in overpass_endpoints:
        try:
            result = fetch_json(
                endpoint + query_params,
                headers={"Accept": "application/json"},
                timeout=20,
            )
            break
        except (urllib.error.URLError, TimeoutError, RuntimeError) as error:
            last_error = error
    if result is None:
        raise RuntimeError("Nearby map search is temporarily unavailable") from last_error
    centres = []
    seen = set()
    for item in result.get("elements", []):
        tags = item.get("tags", {})
        point = item.get("center", item)
        item_lat, item_lon = point.get("lat"), point.get("lon")
        if item_lat is None or item_lon is None:
            continue
        item_key = (item.get("type"), item.get("id"))
        if item_key in seen:
            continue
        seen.add(item_key)
        government_text = " ".join(
            str(tags.get(key, ""))
            for key in ("office", "government", "operator", "operator:type", "name")
        )
        is_government = bool(
            re.search(
                r"government|govt|krishi vibhag|agriculture department|कृषि विभाग|सरकारी",
                government_text,
                re.I,
            )
        )
        centres.append(
            {
                "name": tags.get("name", "Agriculture support centre"),
                "type": "Government agriculture office" if is_government else (tags.get("amenity") or tags.get("office") or "Agriculture support"),
                "isGovernment": is_government,
                "phone": tags.get("phone") or tags.get("contact:phone") or "",
                "address": tags.get("addr:full")
                or ", ".join(filter(None, [tags.get("addr:street"), tags.get("addr:city"), tags.get("addr:state")])),
                "lat": item_lat,
                "lon": item_lon,
                "website": tags.get("website") or "",
            }
        )
    centres.sort(key=lambda centre: (not centre["isGovernment"], distance_km(lat, lon, centre["lat"], centre["lon"])))
    return centres[:12]


def distance_km(lat1, lon1, lat2, lon2):
    import math

    latitude_one = math.radians(lat1)
    latitude_two = math.radians(lat2)
    delta_latitude = math.radians(lat2 - lat1)
    delta_longitude = math.radians(lon2 - lon1)
    haversine = (
        math.sin(delta_latitude / 2) ** 2
        + math.cos(latitude_one) * math.cos(latitude_two) * math.sin(delta_longitude / 2) ** 2
    )
    return 6371 * 2 * math.atan2(math.sqrt(haversine), math.sqrt(1 - haversine))


def disease_alerts(state="", district=""):
    location = " ".join(filter(None, [district.strip(), state.strip(), "India"]))
    query = '"crop disease" OR "pest attack" OR "plant disease"'
    if state.strip():
        query += " " + state.strip()
    if district.strip():
        query += " " + district.strip()
    rss_url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    xml = fetch_text(rss_url)
    items = re.findall(r"<item>(.*?)</item>", xml, re.S | re.I)
    alerts = []
    for item in items[:12]:
        title = xml_value(item, "title")
        if not title:
            continue
        alerts.append(
            {
                "title": title,
                "source": xml_value(item, "source") or "Google News",
                "published": xml_value(item, "pubDate"),
                "link": xml_link(item),
                "location": location,
            }
        )
    return alerts


class CropCareHandler(BaseHTTPRequestHandler):
    def log_message(self, format_string, *args):
        if self.path.startswith("/api/"):
            super().log_message(format_string, *args)

    def send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if parsed.path == "/api/config":
                self.send_json({"aiEnabled": bool(OPENROUTER_API_KEY), "liveDataEnabled": True})
                return
            if parsed.path == "/api/weather":
                values = urllib.parse.parse_qs(parsed.query)
                self.send_json({"ok": True, "data": weather_data(safe_float(values["lat"][0]), safe_float(values["lon"][0]))})
                return
            if parsed.path == "/api/centres":
                values = urllib.parse.parse_qs(parsed.query)
                self.send_json({"ok": True, "data": nearby_centres(safe_float(values["lat"][0]), safe_float(values["lon"][0]))})
                return
            if parsed.path == "/api/alerts":
                values = urllib.parse.parse_qs(parsed.query)
                state = values.get("state", [""])[0]
                district = values.get("district", [""])[0]
                self.send_json({"ok": True, "data": disease_alerts(state, district), "state": state, "district": district})
                return
            self.serve_static(parsed.path)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError) as error:
            self.send_json({"ok": False, "error": str(error)}, status=502 if not isinstance(error, ValueError) else 400)
        except Exception as error:
            self.send_json({"ok": False, "error": "Live service unavailable: %s" % error}, status=502)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/ai":
            self.send_json({"ok": False, "error": "Not found"}, status=404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            mode = payload.get("mode", "chat")
            system = (
                "You are CropCare AI, a cautious agricultural assistant for farmers in India. "
                "Give practical plain-text advice, use metric units, and avoid unsafe pesticide dosage claims. "
                "Recommend following the product label and contacting a local agriculture officer for serious outbreaks. "
                "Never claim certainty from a photo; clearly state when the result is only a likely match."
            )
            if mode == "vision":
                image_data = payload.get("imageData", "")
                if "," in image_data:
                    image_data = image_data.split(",", 1)[1]
                parts = [
                    {"text": "Analyze this crop leaf image. Return ONLY valid JSON with keys crop, disease, confidence, severity, symptoms, cause, treatment, organicSolution, chemicalSolution, prevention, recovery. confidence must be an integer 0-100 and severity must be Low, Medium, or High. If uncertain, say Unknown and use a low confidence."},
                    {"inline_data": {"mime_type": payload.get("mimeType", "image/jpeg"), "data": image_data}},
                ]
                answer = parse_json_answer(
                    openrouter_generate(
                        parts[0]["text"],
                        system_instruction=system,
                        image_data=image_data,
                        mime_type=payload.get("mimeType", "image/jpeg"),
                    )
                )
                self.send_json({"ok": True, "data": answer})
                return
            if mode == "recommend":
                prompt = (
                    "Recommend the best crop for an Indian farmer. Return ONLY valid JSON with keys crop and reason. "
                    "Inputs: state=%s, soil=%s, season=%s. Keep the reason under 45 words."
                    % (payload.get("state", ""), payload.get("soil", ""), payload.get("season", ""))
                )
                answer = parse_json_answer(openrouter_generate(prompt, system_instruction=system))
                self.send_json({"ok": True, "data": answer})
                return
            message = str(payload.get("message", "")).strip()
            context = str(payload.get("context", "")).strip()
            answer = openrouter_generate(
                "Farmer question:\n%s\n\nRecent crop context:\n%s" % (message, context),
                system_instruction=system,
            )
            self.send_json({"ok": True, "data": {"reply": answer}})
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError, json.JSONDecodeError) as error:
            self.send_json({"ok": False, "error": str(error)}, status=502)
        except Exception as error:
            self.send_json({"ok": False, "error": "AI service unavailable: %s" % error}, status=502)

    def serve_static(self, path):
        relative = urllib.parse.unquote(path.lstrip("/")) or "index.html"
        file_path = (ROOT / relative).resolve()
        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_error(403)
            return
        if not file_path.is_file():
            self.send_error(404)
            return
        content_type = "text/html; charset=utf-8" if file_path.suffix == ".html" else "text/plain; charset=utf-8"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    ThreadingHTTPServer(("0.0.0.0", port), CropCareHandler).serve_forever()