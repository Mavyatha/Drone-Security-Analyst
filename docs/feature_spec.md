# Feature Specification & Requirements Traceability Matrix

## 1. Product Value Proposition

The **Drone Security Analyst Agent** enhances physical property security with automated, continuous aerial monitoring. Operating from a docked security drone, the agent fuses live drone telemetry with video frame analysis to detect vehicles, people, and anomalous activities in real time, trigger rule-based security alerts, index every frame for rapid historical search, and empower operators to query property history in natural language.

### Key Value Pillars
1. **Automated Threat & Anomaly Detection**: Replaces passive video recording with active, rule-grounded detection of restricted-zone intrusions, late-night loitering, repeated suspicious vehicle visits, and drone telemetry anomalies.
2. **Searchable Frame-by-Frame Intelligence**: Indexes structured objects, colors, activities, locations, and timestamps using SQLite FTS5 and relational tables so operators can retrieve evidence in milliseconds (e.g., *"show all blue truck sightings"*).
3. **Grounded AI Security Analyst**: Uses a LangChain tool-calling agent backed by bounded context retrieval—answering follow-up questions strictly from database records without hallucinating sightings or timestamps.

---

## 2. Core Key Requirements (Assignment Summary)

1. **Telemetry & Frame Ingestion Pipeline**: Process drone telemetry (timestamp, GPS, altitude, status, location, camera angle, session ID) alongside both simulated text frame feeds (Demo Mode) and real uploaded videos via OpenCV (Vision Mode).
2. **Structured AI Vision Analysis & Event/Alert Engine**: Extract validated Pydantic schemas (`objects`, `attributes`, `activities`, `location`) from frames, apply configurable security rules, and persist alerts (`Low`, `Medium`, `High`, `Critical`) with acknowledge/resolve workflows.
3. **Frame-by-Frame Indexing, Context Management & Grounded Agent**: Index every frame and extracted entity in a relational + full-text searchable database, maintain bounded session context, generate a 1-sentence session summary, and expose tools to a LangChain Security Analyst Agent.

---

## 3. Complete Requirements Checklist & Module Mapping

| ID | Source | Requirement | Mapped Module / File | Status |
|---|---|---|---|---|
| REQ-01 | PDF + Prompt | Simulated drone telemetry (timestamp, lat, lon, alt, status, location, camera, session ID) | `src/simulator/generator.py`, `src/telemetry/processor.py` | Implemented & Verified |
| REQ-02 | PDF + Prompt | Simulated video frame descriptions (e.g., Blue Ford F150 at gate, people at garage, midnight gate, restricted zone) clearly marked as simulated | `data/sample_frames.json`, `src/simulator/generator.py` | Implemented & Verified |
| REQ-03 | Prompt | Real video upload (MP4/AVI), configurable frame sampling via OpenCV, frame IDs, timestamps, thumbnails | `src/video/processor.py` | Implemented & Verified |
| REQ-04 | PDF + Prompt | VLM analysis identifying people, vehicles, trucks, cars, colors, activities, location; Pydantic validation; separated Demo vs. Vision modes; graceful missing-key handling | `src/vision/analyzer.py`, `src/vision/schemas.py` | Implemented & Verified |
| REQ-05 | PDF + Prompt | Configurable event detection rules (vehicle entry, repeated vehicle, restricted zone, loitering, night activity, main gate anomaly, altitude out-of-range) | `src/detection/engine.py`, `config/settings.py` | Implemented & Verified |
| REQ-06 | PDF + Prompt | Security alert engine with Alert ID, severity (Low/Medium/High/Critical), rule, frame link, status (Open/Acknowledged/Resolved) | `src/alerts/engine.py` | Implemented & Verified |
| REQ-07 | PDF + Prompt | Frame-by-frame indexing system (SQLite FTS5 + B-tree indexes; search by object, color, event type, location, time range, session) | `src/indexing/service.py`, `src/database/models.py` | Implemented & Verified |
| REQ-08 | PDF + Prompt | Relational DB design (`monitoring_sessions`, `telemetry`, `frames`, `detected_objects`, `events`, `alerts`, `agent_conversations`) supporting SQLite & PostgreSQL | `src/database/models.py`, `src/database/session.py`, `src/database/repository.py` | Implemented & Verified |
| REQ-09 | PDF + Prompt | Context management module (bounded session history, repeated sightings, recent alerts; prevents dumping entire DB to LLM) | `src/context/manager.py` | Implemented & Verified |
| REQ-10 | PDF + Prompt | LangChain AI Analyst Agent with DB-backed tools (search frames, events, alerts, telemetry, count sightings, summarize session) and strict anti-hallucination grounding | `src/agent/analyst.py`, `src/agent/tools.py` | Implemented & Verified |
| REQ-11 | PDF Bonus + Prompt | 1-sentence monitoring session/video summary generated from stored database records | `src/summarization/summarizer.py` | Implemented & Verified |
| REQ-12 | Prompt | Streamlit 11-page interactive dashboard (Overview, Start Monitoring, Upload Video, Frame Analysis, Telemetry, Event Timeline, Alerts, Frame Search, AI Chat, Summary, Settings) | `app.py`, `src/ui/` | Implemented & Verified |
| REQ-13 | PDF + Prompt | Comprehensive Pytest suite (unit + integration + negative cases + mocked AI calls) | `tests/` | Implemented & Verified |
| REQ-14 | PDF + Prompt | Documentation (`README.md`, `architecture.md`, `testing.md`, `deployment.md`), final report (Markdown + PDF), demo script with voiceover | `README.md`, `docs/` | Implemented & Verified |
| REQ-15 | PDF + Prompt | Deployment readiness (Streamlit Community Cloud, `.streamlit/config.toml`, `.env.example`, `.gitignore`, PostgreSQL support) | `.streamlit/config.toml`, `requirements.txt`, `docs/deployment.md` | Implemented & Verified |

---

## 4. Documented Assumptions

1. **Docked Drone Patrol Pattern**: The drone operates along fixed property waypoints (`Main Gate`, `Garage`, `Driveway`, `Back Fence`, `Loading Dock`, `Restricted Zone`) with known camera orientations (`North-Gate`, `East-Garage`, `Perimeter-South`, etc.) and configurable safe altitude bounds (5m–120m).
2. **Mode Separation & Honesty**:
   - **Demo Mode** processes curated or simulated text frame descriptions (`data/sample_frames.json` or synthetic patrol scenarios) through an explicit structured-text parser/rule-based extractor (`analysis_mode="simulated_demo"`). It never claims a Vision Language Model inspected an image pixel array.
   - **Vision Mode** extracts image frames from uploaded MP4/AVI videos via OpenCV, stores thumbnails, and sends image bytes to a configured VLM (`OpenAI GPT-4o-mini`, `Google Gemini Flash`, or `Hugging Face BLIP`).
3. **Graceful Offline / No-Key Operation**: If `OPENAI_API_KEY`, `GOOGLE_API_KEY`, and `HUGGINGFACEHUB_API_TOKEN` are unset, Demo Mode, frame indexing, event detection, alert management, rule-based/deterministic DB agent tool-routing fallback, and session summarization continue to work cleanly without crashing, while Vision Mode displays a clear configuration banner.
4. **Database Portability**: SQLite + SQLite FTS5 is used locally for zero-config full-text indexing; when `DATABASE_URL` points to PostgreSQL (e.g., Supabase), the database layer automatically switches to SQLAlchemy ORM + PostgreSQL `ILIKE` / `to_tsvector` queries so cloud deployments persist data across restarts.
5. **Night-Hours Definition**: Configurable via `NIGHT_START_HOUR` (default `22`, i.e., 22:00) and `NIGHT_END_HOUR` (default `5`, i.e., 05:00), inclusive of midnight (`00:01`).
6. **Epistemic Grounding**: The LangChain Security Analyst Agent is instructed and constrained to cite only records returned by its database tools and explicitly report `"Not found in the database"` when queries match zero records.
