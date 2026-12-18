# CropCare AI

Mobile-first crop assistance web app with live AI crop-image analysis, farmer chat, crop recommendations, weather, nearby agriculture centres, and disease-news alerts.

## Deploy to GitHub + Vercel (mobile-friendly)

1. Extract this ZIP and upload the **contents of this folder** to a GitHub repository (not the containing folder as an extra nested level).
2. Import that repository at https://vercel.com/new. Vercel detects the static `index.html` and Python functions in `api/`.
3. In Vercel → Project → Settings → Environment Variables, add `OPENROUTER_API_KEY` with your private OpenRouter key. Optionally add `OPENROUTER_MODEL` (default: `google/gemini-2.5-flash`).
4. Redeploy after saving environment variables.
5. Open the deployment URL and test the AI assistant, crop recommendation, and leaf scan. Allow location access to test weather and nearby centres.

**Never paste the real API key into `index.html`, GitHub, `.env.example`, screenshots, or chat.** The key is read only by the Python API function.

## API routes

- `GET /api/config` — reports whether live AI is configured (never returns the key).
- `POST /api/ai` — chat, vision, and crop recommendation modes.
- `GET /api/weather?lat=...&lon=...` — Open-Meteo current weather.
- `GET /api/centres?lat=...&lon=...` — nearby agriculture-support places from OpenStreetMap Overpass.
- `GET /api/alerts?state=...&district=...` — crop-disease news feed.

## Local run

Requires Python 3.11+. No third-party Python packages are required.

```bash
# Windows
py -3.11 server.py

# macOS/Linux
python3 server.py
```

Set `OPENROUTER_API_KEY` in your local environment before starting the server to enable live AI.

## Important notes

- AI outputs are informational and can be wrong. Confirm disease and treatment decisions with a local agriculture expert; always follow pesticide labels.
- Weather and location-based features require an internet connection and browser location permission. OpenStreetMap Overpass and Google News RSS are third-party services and may occasionally be unavailable or rate-limited.
- Login and scan history are stored in the visitor's browser `localStorage`; they are not synced across devices or backed up to a cloud database.
- The app's English/Hindi/Marathi switch currently translates selected interface labels, not every screen.
- Vercel Python Functions are documented as Beta; function duration and request-size limits apply. Image uploads are resized in the browser before being sent to the AI endpoint.
