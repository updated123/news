# news — Airline X Posts Impact API

Groq-powered API that scores **price & seat demand impact** from the **latest 5 X posts** for Indian airlines (via [nitter.net](https://nitter.net)).

Supported airlines: **IndiGo**, **Air India**, **Akasa Air**

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set GROQ_API_KEY in .env
```

## Run locally

```bash
uvicorn api.main:app --reload --port 8000
```

## API

```bash
curl "http://localhost:8000/api/airline/x-posts?airline=indigo"
curl "http://localhost:8000/api/airline/x-posts?airline=air-india"
curl "http://localhost:8000/api/airline/x-posts?airline=akasa"
curl http://localhost:8000/api/airlines
curl http://localhost:8000/health
```

Legacy alias (same response):

```bash
curl "http://localhost:8000/api/airline/impact?airline=indigo"
```

### Response

Returns only scored posts:

```json
{
  "posts": [
    {
      "id": "...",
      "url": "...",
      "posted_at": "...",
      "text": "...",
      "impact_score": -1,
      "impact_label": "negative",
      "thinking": "...",
      "impacted_routes": [{"origin": "DEL", "destination": "*", "note": ""}]
    }
  ]
}
```

## Deploy on Render

1. Push this repo to GitHub  
2. [Render Dashboard](https://dashboard.render.com) → **New +** → **Blueprint** (or Web Service)  
3. Connect `https://github.com/updated123/news`  
4. Set environment variable: **`GROQ_API_KEY`** (secret)  
5. Deploy — `render.yaml` is included

Live URL example:

```bash
curl "https://YOUR-SERVICE.onrender.com/api/airline/x-posts?airline=indigo"
```

**Note:** Each request runs Groq on up to 5 posts (~30–90s). Increase Postman timeout or use Render paid plan for longer requests.
