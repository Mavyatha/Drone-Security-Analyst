# Drone Security Analyst Agent

> **FlytBase AI Engineer Assignment Prototype** — Automated property security monitoring combining simulated drone telemetry, OpenCV video frame sampling, Vision Language Model (VLM) analysis, rule-based security alerts, SQLite FTS5 frame-by-frame indexing, bounded context management, and a grounded LangChain Security Analyst Agent inside an 11-page Streamlit dashboard.

---

## 1. Project Overview & Problem Statement

A docked autonomous security drone patrolling a fixed property daily generates continuous telemetry (GPS coordinates, altitude, camera gimbal angle, flight status) alongside visual video feeds. Passive video recording forces human operators to manually scrub hours of footage after an incident.

The **Drone Security Analyst Agent** solves this by:
1. **Fusing telemetry and frame analysis** into validated structured records (`objects`, `color`, `activities`, `location`, `timestamp`).
2. **Evaluating configurable security rules** in real time to raise prioritized alerts (`Low`, `Medium`, `High`, `Critical`) only when actionable conditions occur (avoiding alert fatigue on normal daytime traffic).
3. **Indexing every frame** in a relational database + **SQLite FTS5** full-text index for sub-second historical search (e.g., *"show all blue truck sightings"*).
4. **Powering a grounded LangChain AI Analyst Agent** with bounded context management and a **1-sentence session summarizer** that answer operator questions strictly from verified database records.

---

## 2. Features Implemented

- **Two Clearly Separated Modes**:
  - **Demo Mode (`simulated_demo`)**: Processes curated or synthetic patrol telemetry and text frame descriptions (`data/sample_frames.json` and multi-scenario drills) with zero API keys required. Clearly tagged `is_simulated=True` — never claims a VLM inspected image pixels.
  - **Vision Mode (`real_video_vlm`)**: Uses **OpenCV** to sample uploaded MP4/AVI/MOV/MKV videos at configurable intervals, generates frame IDs, timestamps, and JPEG thumbnails, and analyzes real images via **OpenAI Vision (`gpt-4o-mini`)**, **Google Gemini (`gemini-2.0-flash`)**, or **Hugging Face (`Salesforce/blip-image-captioning-base`)**.
- **Pydantic Structured Output Validation**: Validates every telemetry payload (`TelemetrySchema`) and frame analysis (`FrameAnalysisSchema`) before persistence.
- **7 Configurable Event & Alert Rules**:
  - Vehicle entry / detection logging
  - Repeated vehicle sighting detection (`>= REPEATED_VEHICLE_THRESHOLD`)
  - Restricted-zone intrusion (`RESTRICTED_ZONES`)
  - Person loitering detection (`>= LOITERING_THRESHOLD_COUNT` or loitering cue)
  - Night-hours person detection (`NIGHT_START_HOUR`–`NIGHT_END_HOUR`, including `00:01`)
  - Main gate anomaly detection
  - Drone altitude out-of-bounds (`MIN_ALTITUDE_METERS`–`MAX_ALTITUDE_METERS`)
- **Alert Lifecycle Console**: View, filter, acknowledge, resolve, and annotate alerts (`Open -> Acknowledged -> Resolved`).
- **Frame-by-Frame Database Indexing**: Search by object (`truck`, `person`), color (`blue`), event type, location (`Main Gate`), time window, monitoring session, or free-text FTS5 query.
- **Bounded Context Management**: `ContextManager` supplies capped recent events, active alerts, repeated object counts, and query-relevant frames to the LLM rather than dumping the entire database.
- **LangChain AI Security Analyst Agent**: Exposes 6 database tools (`search_frames`, `search_events`, `search_alerts`, `retrieve_telemetry`, `count_object_sightings`, `summarize_session`) with deterministic grounded tool-routing fallback when offline.
- **1-Sentence Session Summary (Bonus)**: Generates factual 1-sentence executive summaries directly from database counts and alert distributions.
- **11-Page Streamlit Dashboard**: Home/Overview, Start Monitoring, Upload Video, Frame Analysis, Telemetry, Event Timeline, Security Alerts, Frame Search, AI Security Analyst Chat, Session Summary, and System Settings.

---

## 3. Architecture

```mermaid
flowchart LR
    A["Simulated Feed / Uploaded Video"] --> B["Telemetry + OpenCV Frame Sampler"]
    B --> C["Demo Parser / VLM Analyzer"]
    C --> D["Event Detection & Alert Rules"]
    D --> E["SQLAlchemy DB + SQLite FTS5 Index"]
    E --> F["Bounded Context Manager"]
    F --> G["LangChain Security Analyst Agent"]
    E --> H["1-Sentence Summarizer"]
    G --> I["11-Page Streamlit Dashboard"]
    H --> I
```

See [docs/architecture.md](docs/architecture.md) for the complete system diagram and database ER schema, and [docs/feature_spec.md](docs/feature_spec.md) for the requirements traceability matrix.

---

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Language & Runtime | Python 3.11+ (verified on Python 3.14.4) |
| Dashboard | Streamlit (`>=1.40.0`) |
| Computer Vision | OpenCV (`opencv-python-headless`), Pillow |
| VLM & LLM Orchestration | LangChain (`langchain`, `langchain-core`, `langchain-openai`, `langchain-google-genai`), OpenAI, Google GenAI, Hugging Face Inference API |
| Validation & Config | Pydantic v2, `pydantic-settings`, `python-dotenv` |
| Database & Indexing | SQLAlchemy 2.x, SQLite + SQLite FTS5 (`porter unicode61`), PostgreSQL-compatible (`psycopg2-binary`) |
| Testing & Reporting | Pytest, Streamlit `AppTest`, `fpdf2` |

---

## 5. Project Structure

```text
Drone_security/
├── app.py                          # 11-page Streamlit dashboard entry point
├── requirements.txt                # Production & cloud deployment dependencies
├── pyproject.toml                  # Pytest & project metadata
├── .env.example                    # Environment variables template (no secrets)
├── .gitignore                      # Excludes .env, .venv, *.db, runtime uploads
├── .streamlit/config.toml          # Streamlit dark theme & upload configuration
├── config/
│   └── settings.py                 # Typed Settings loader (.env + st.secrets)
├── data/
│   └── sample_frames.json          # Canonical simulated frames & telemetry
├── src/
│   ├── pipeline.py                 # End-to-end Demo & Vision pipeline facade
│   ├── simulator/generator.py      # Patrol scenario & telemetry simulator
│   ├── telemetry/processor.py      # Telemetry validation & operational enrichment
│   ├── video/processor.py          # OpenCV interval frame sampler & thumbnailer
│   ├── vision/
│   │   ├── schemas.py              # Pydantic schemas (TelemetrySchema, FrameAnalysisSchema)
│   │   └── analyzer.py             # SimulatedDemoAnalyzer & VLMFrameAnalyzer
│   ├── detection/engine.py         # 7 configurable security & safety rules
│   ├── alerts/engine.py            # Alert persistence & Open/Ack/Resolve workflow
│   ├── database/
│   │   ├── models.py               # 7 SQLAlchemy ORM tables + B-tree indexes
│   │   ├── session.py              # Engine, WAL pragmas, FTS5 DDL initialization
│   │   └── repository.py           # Clean CRUD & aggregate query layer
│   ├── indexing/service.py         # SQLite FTS5 upsert & hybrid multi-filter search
│   ├── context/manager.py          # Token-bounded context snapshot builder
│   ├── agent/
│   │   ├── tools.py                # 6 LangChain @tool database functions
│   │   └── analyst.py              # LangChain tool-calling agent + offline fallback
│   ├── summarization/summarizer.py # Factual 1-sentence session summarizer
│   └── ui/helpers.py               # Severity badges & CSV export utilities
├── tests/                          # Pytest unit, integration & Streamlit UI tests
├── scripts/
│   ├── run_demo.py                 # CLI end-to-end demonstration script
│   └── generate_pdf_report.py      # Converts docs/final_report.md to PDF
└── docs/
    ├── feature_spec.md             # Value spec, checklist & assumptions
    ├── architecture.md             # Mermaid architecture & ER diagrams
    ├── testing.md                  # QA test matrix & negative cases
    ├── deployment.md               # GitHub + Streamlit Cloud + Supabase guide
    ├── final_report.md             # Comprehensive assignment report
    └── demo_video_script.md        # Screen-recording & voiceover outline
```

---

## 6. Installation & Windows Setup

### Prerequisites
- Python 3.11 or newer
- Git

### Virtual Environment Setup (Windows PowerShell)

```powershell
git clone <YOUR_PRIVATE_REPO_URL>
cd Drone_security

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install -r requirements.txt
```

### Environment Variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

> **Offline / Zero-Key Ready:** Demo Mode, SQLite FTS5 indexing, event detection, alert management, session summarization, and the grounded AI Analyst tool-router all run completely offline without any API keys.

To enable **Vision Mode** (real video frame understanding) and LLM-powered natural-language synthesis, set at least one key in `.env`:

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLite local path or PostgreSQL URL | `sqlite:///./data/runtime/drone_security.db` |
| `VLM_PROVIDER` | `auto`, `openai`, `gemini`, `huggingface`, `mock` | `auto` |
| `AGENT_PROVIDER` | `auto`, `openai`, `gemini`, `rule_based` | `auto` |
| `OPENAI_API_KEY` | Enables OpenAI `gpt-4o-mini` Vision + Agent | `""` |
| `GOOGLE_API_KEY` | Enables Gemini `gemini-2.0-flash` Vision + Agent | `""` |
| `HUGGINGFACEHUB_API_TOKEN` | Enables HF BLIP image captioning | `""` |
| `FRAME_SAMPLE_INTERVAL_SEC` | Seconds between OpenCV frame samples | `2.0` |
| `NIGHT_START_HOUR` / `NIGHT_END_HOUR` | Night-hours rule window | `22` / `5` |

---

## 7. Running the Application

### Launch the Streamlit Dashboard

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

### Using Demo Mode
1. Open **Start Monitoring** (or click **Run Quick Simulated Property Patrol** on **Home / Overview**).
2. Choose a scenario (e.g., *Standard 24-Hour Property Patrol*) and click **Start Simulated Monitoring Session**.
3. Explore **Frame Analysis**, **Telemetry**, **Event Timeline**, **Security Alerts**, **Frame Search**, **AI Security Analyst Chat**, and **Session Summary**.

### Uploading a Real Video (Vision Mode)
1. Ensure `OPENAI_API_KEY`, `GOOGLE_API_KEY`, or `HUGGINGFACEHUB_API_TOKEN` is configured in `.env`.
2. Navigate to **Upload Video** in the sidebar.
3. Upload an `.mp4`, `.avi`, `.mov`, or `.mkv` file, set the sampling interval (e.g., `2.0` seconds) and location, and click **Extract Frames & Run VLM Analysis**.

### Run the CLI Demo Script

```powershell
.\.venv\Scripts\python.exe scripts\run_demo.py
```

---

## 8. How Database Indexing Works

1. **Normalized Relational Tables**: `FrameRecord` stores timestamp, location, description, and mode (`is_simulated`), while `DetectedObject` normalizes `object_type` (e.g., `truck`, `person`), `label`, and `color` with composite B-tree indexes.
2. **SQLite FTS5 Virtual Table (`frames_fts`)**: `FrameIndexingService.index_frame()` indexes concatenated `location`, `description`, `objects_text`, `colors_text`, `activities_text`, and `events_text` using the `porter unicode61` tokenizer for stemmed keyword matching.
3. **Hybrid Search**: `search_frames()` intersects FTS5 `MATCH` rankings with exact SQL filters (`object_type`, `color`, `event_type`, `location`, `start_time..end_time`, `session_id`).
4. **PostgreSQL Compatibility**: If `DATABASE_URL` points to PostgreSQL (e.g., Supabase), the service transparently falls back to indexed `ILIKE` relational queries.

---

## 9. How the LangChain AI Analyst Agent Works

1. `ContextManager.build_context()` retrieves a strictly bounded snapshot (`MAX_CONTEXT_EVENTS=15`, `MAX_CONTEXT_FRAMES=10`, `MAX_CONTEXT_ALERTS=10`) plus repeated object counts.
2. `SecurityAnalystAgent` binds 6 LangChain `@tool` functions (`search_frames`, `search_events`, `search_alerts`, `retrieve_telemetry`, `count_object_sightings`, `summarize_session`) to `ChatOpenAI` or `ChatGoogleGenerativeAI` via `.bind_tools()`.
3. When no LLM API key is configured, the agent uses a deterministic grounded tool-router that invokes the exact same LangChain `@tool` functions against the database.
4. **Anti-Hallucination Guardrail**: Both paths strictly report only retrieved records and explicitly reply `"not found in the database"` when queries match zero rows.

---

## 10. Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

Automated tests use isolated temporary SQLite databases and mocked VLM/LLM calls (`tests/test_video_and_vision.py`, `tests/test_context_agent_and_summary.py`) plus Streamlit `AppTest` verification across all 11 dashboard pages (`tests/test_streamlit_app.py`). See [docs/testing.md](docs/testing.md).

---

## 11. Deployment

See [docs/deployment.md](docs/deployment.md) for full instructions on pushing to a **private GitHub repository** (inviting `assignments@flytbase.com`), deploying to **Streamlit Community Cloud**, and connecting optional **Supabase PostgreSQL** for persistent cloud storage.

---

## 12. Limitations & Future Improvements

- **Limitations**:
  - Cross-frame object re-identification in Demo/VLM mode matches by normalized object label and color rather than visual Re-ID embeddings or license-plate OCR.
  - Local SQLite and uploaded thumbnails reset on ephemeral cloud containers unless external PostgreSQL (`DATABASE_URL`) and object storage (S3/Supabase Storage) are configured.
- **Future Improvements**:
  - Real-time RTSP/WebRTC drone video stream ingestion with edge YOLO pre-filtering before VLM captioning.
  - License-plate OCR and visual Re-ID embeddings (e.g., CLIP/SigLIP) stored in `pgvector` for semantic frame search.
  - Automated webhook/SMS/Slack dispatch for `Critical` alerts.
