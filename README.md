# news — Airline Impact API

Groq-powered API that scores **price & seat demand impact** for Indian airlines using:

1. **X posts** (via [nitter.net](https://nitter.net)) — latest 10 posts  
2. **[aviationa2z.com](https://aviationa2z.com)** — recent news (last 2 days)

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
curl "http://localhost:8000/api/airline/impact?airline=indigo"
curl "http://localhost:8000/api/airline/impact?airline=air-india"
curl "http://localhost:8000/api/airline/impact?airline=akasa"
curl http://localhost:8000/api/airlines
curl http://localhost:8000/health
```

### Response (summary)

- `overall_impact_score`: `+1` | `-1` | `0`
- `overall_thinking`: reasoning
- `key_impacted_routes`: e.g. `["DEL-*", "IXC-*"]`
- `x_posts`: scored X posts
- `aviation_a2z_articles`: scored A2Z articles

## Deploy on Render

1. Push this repo to GitHub  
2. [Render Dashboard](https://dashboard.render.com) → **New +** → **Blueprint** (or Web Service)  
3. Connect `https://github.com/updated123/news`  
4. Set environment variable: **`GROQ_API_KEY`** (secret)  
5. Deploy — `render.yaml` is included

Live URL example:

```bash
curl "https://YOUR-SERVICE.onrender.com/api/airline/impact?airline=indigo"
```

**Note:** Each request takes ~3–4 minutes (20 Groq calls). Render free tier request timeout is 30s — use a paid plan or background job for production, or reduce `INDIGO_X_POST_LIMIT` and `A2Z_NEWS_LIMIT` in env.
