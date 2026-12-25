# BrandQA

**Creative quality assurance before launch and during live campaigns.**

BrandQA helps marketing teams decide what to keep, what to change, and why. It checks creative assets against brand rules, audience needs, and campaign goals, then connects recommendations to actual campaign results.

## Features

| Workflow | What you can do |
| --- | --- |
| Brand setup | Create company workspaces, import guidelines from PDF, JSON, or text, approve rules, and save audience profiles and reference logos. |
| Creative review | Analyze images and PDF pages. Inspect OCR, typography, contrast, layout, estimated attention, logo use, and product claims. |
| Decisions | Review seven dimensions with evidence and gaps. Compare versions, spot near duplicates, and copy an image-specific editing prompt. |
| Market research | Discover competitors, compare websites, analyze Instagram captions and customer reviews, and refresh trends daily. |
| Landing pages | Audit a URL, check PageSpeed metrics, and optionally compare the page with an ad. |
| Campaign learning | Import CSV or Meta Ads results, find similar past creatives, flag missed targets, and track revisions and A/B outcomes. |

## Architecture

```mermaid
flowchart TD
    UI[Next.js · React · TypeScript] --> API[Python · FastAPI]
    API --> Vision[OpenCV · Pillow · OCR]
    API --> Context[Brand rules · Market research · Campaign history]
    Vision --> QA[Azure GPT-4.1 · Brand, audience and evidence reviews]
    Context --> QA
    QA --> Report[Findings and prioritized recommendations]
    Report --> DB[(SQLite)]
    API --> Monitor[Monitoring and impact measurement]
    Monitor --> DB
    DB --> Context
```

The seven checks cover brand consistency, messaging, audience fit, trend relevance, creative effectiveness, historical learning, and campaign alignment. Attention maps are estimates. Creative comparisons indicate fit, not measured sales lift.

## Run locally

Use Python 3.12 and Node.js 22 LTS. Run these commands in PowerShell.

**1. Install the backend and prepare configuration**

```powershell
git clone https://github.com/ShlokGarg22/brandqa.git
cd brandqa
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`, and `AZURE_OPENAI_API_KEY` in `.env` for AI reviews. Optional integrations in [.env.example](.env.example) enable Azure OCR, Firecrawl, PageSpeed, Tavily, SerpApi, and Apify.

**2. Start the API**

```powershell
.\.venv\Scripts\python.exe -m uvicorn brandqa.api:app --host 127.0.0.1 --port 8000
```

**3. Start the frontend in a second terminal from the repository root**

```powershell
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open [BrandQA](http://127.0.0.1:3000), create a company, save its guidelines, and upload a creative. Select **Compare creatives** when uploading multiple versions.

Workspaces and uploads are stored locally in `data/reports.sqlite3`. Enabled cloud services receive relevant inputs. Keep `.env` and `data/` private.

[Architecture](docs/02-IMPLEMENTATION-ARCHITECTURE.md) · [Testing guide](docs/03-RUN-TEST-ROADMAP.md) · [Local API docs](http://127.0.0.1:8000/docs)
