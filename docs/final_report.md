# Drone Security Analyst Agent — Final Assignment Report

**Project:** FlytBase AI Engineer Assignment  
**Author:** Mavyatha Paireddy  
**Repository:** Private GitHub Repository (`drone-security-analyst`)  

---

## 1. Problem Statement & Objectives

Property security teams using autonomous docked drones receive continuous telemetry (GPS coordinates, altitude, flight status, camera orientation) and video feeds. Reviewing hours of raw video manually is slow and error-prone. The objective of this assignment is to build a functional **Drone Security Analyst Agent** prototype that:
1. Processes simulated drone telemetry and video frames (plus real uploaded video via OpenCV).
2. Extracts structured objects, attributes, and activities via Vision Language Model (VLM) / Demo parsing.
3. Evaluates contextual security rules to raise prioritized real-time alerts (`Low`, `Medium`, `High`, `Critical`).
4. Implements a cross-domain **frame-by-frame indexing system** searchable by object, color, event, location, and time range.
5. Uses **bounded context management** and a **LangChain AI Analyst Agent** to answer operator questions strictly from stored records—including a bonus **1-sentence session summary** and follow-up Q&A.

---

## 2. Feature Specification & Value Proposition

The system enhances physical security with automated aerial monitoring across three core pillars:
- **Real-Time Contextual Threat Detection**: Combines visual detections with telemetry (timestamp, zone classification, altitude) to flag restricted-zone intrusions, late-night presence, loitering, repeated vehicle sightings, and drone altitude anomalies while suppressing false alerts on routine daytime activity.
- **Sub-Second Frame-by-Frame Search**: Normalizes every frame and detected object into indexed relational tables backed by SQLite FTS5 (`porter unicode61`).
- **Grounded Natural-Language Investigation**: Enables operators to ask follow-up questions (*"How many times did the blue truck appear?"*, *"Which alerts require attention?"*) without hallucinating unseen events.

---

## 3. System Architecture

The application uses a 14-component modular Python architecture (`src/`):
- **Ingestion**: `src/simulator/` (synthetic patrol scenarios & `data/sample_frames.json`) and `src/video/` (OpenCV `cv2.VideoCapture` interval frame sampler + JPEG thumbnailer).
- **Telemetry & Vision**: `src/telemetry/` (`TelemetrySchema` validation + night/zone/altitude enrichment) and `src/vision/` (`SimulatedDemoAnalyzer` clearly separated from `VLMFrameAnalyzer` using `FrameAnalysisSchema` Pydantic validation).
- **Detection & Alerts**: `src/detection/` (7 configurable rules) and `src/alerts/` (`Open -> Acknowledged -> Resolved` lifecycle).
- **Storage & Indexing**: `src/database/` (7 SQLAlchemy ORM tables: `monitoring_sessions`, `telemetry`, `frames`, `detected_objects`, `events`, `alerts`, `agent_conversations`) and `src/indexing/` (SQLite FTS5 + B-tree indexes, PostgreSQL-portable).
- **Intelligence & UI**: `src/context/` (bounded `ContextManager`), `src/agent/` (LangChain `@tool` calling agent + offline grounded router), `src/summarization/` (1-sentence factual summarizer), and `app.py` (11-page Streamlit dashboard).

---

## 4. Technology Selection & VLM Justification

### Why Python + Streamlit + SQLAlchemy + SQLite FTS5
- **Streamlit** enables rapid, clean engineering demonstration across 11 dedicated operational views (Overview, Start Monitoring, Upload Video, Frame Analysis, Telemetry, Event Timeline, Security Alerts, Frame Search, AI Chat, Session Summary, System Settings) and deploys directly from GitHub to Streamlit Community Cloud.
- **SQLAlchemy 2.x + SQLite FTS5** provides zero-config local full-text search with `porter unicode61` stemming while keeping `DATABASE_URL` portable to **Supabase PostgreSQL** in cloud deployments.

### VLM Selection & Justification (GPT-4o-mini / Gemini 2.0 Flash / BLIP vs. CLIP)
- **Why Generative VLMs (OpenAI `gpt-4o-mini`, Gemini `gemini-2.0-flash`) & BLIP over CLIP alone**:
  - **CLIP** is a zero-shot embedding/classification model: it scores similarity against a fixed candidate label list, which cannot natively produce rich, free-form scene captions, multi-object attributes, or complex activity descriptions (*"Two people walking near the garage"*).
  - **BLIP (`Salesforce/blip-image-captioning-base`)** generates natural image captions for lightweight open-source inference, which our `StructuredDescriptionParser` converts into structured objects and colors.
  - **GPT-4o-mini / Gemini 2.0 Flash** directly produce validated JSON matching `FrameAnalysisSchema` (`objects`, `attributes.color`, `activities`, `potential_security_notes`) in a single call, making them ideal for production security reasoning while keeping BLIP supported as an open-source Hugging Face option.
- **Strict Separation of Demo vs. Vision Modes**: Demo Mode sets `analysis_mode="simulated_demo"` and `is_simulated=True` so simulated text descriptions are never misrepresented as real VLM pixel analysis.

---

## 5. Agent Design, Context Management & Frame Indexing

- **Context Management (`ContextManager`)**: Instead of dumping all database rows into the LLM prompt (which fails at scale), `build_context()` retrieves at most `MAX_CONTEXT_EVENTS=15`, `MAX_CONTEXT_FRAMES=10` (filtered via FTS5 relevance to the user query), `MAX_CONTEXT_ALERTS=10`, and aggregated repeated-object counts.
- **LangChain Agent (`SecurityAnalystAgent`)**: Uses `langchain_core` `@tool` bindings (`search_frames`, `search_events`, `search_alerts`, `retrieve_telemetry`, `count_object_sightings`, `summarize_session`) with `.bind_tools()`. When API keys are absent, a deterministic grounded tool-router invokes the exact same tools against the DB. Both paths enforce strict grounding and return `"not found in the database"` when zero records match.
- **Frame Indexing (`FrameIndexingService`)**: Combines SQLite FTS5 (`frames_fts`) for free-text queries with B-tree indexed relational filters on `detected_objects.object_type`, `detected_objects.color`, `events.event_type`, `frames.location`, and `frames.timestamp`.

---

## 6. Event Detection & Security Alerts

Seven configurable rules evaluate every frame + telemetry snapshot:
1. `VEHICLE_DETECTED` / `VEHICLE_ENTERING` (Info log, no false alarm on single daytime entry)
2. `REPEATED_VEHICLE_SIGHTING` (Medium/High alert when count >= 2)
3. `RESTRICTED_ZONE_INTRUSION` / `RESTRICTED_ZONE_VEHICLE` (High/Critical alert)
4. `PERSON_LOITERING` (High/Critical alert on loitering cues or repeated sightings at sensitive gates)
5. `NIGHT_PERSON_DETECTED` (High alert during configured night hours, e.g., `22:00–05:00`)
6. `ALTITUDE_OUT_OF_RANGE` (Medium safety alert outside `5m–120m`)
7. `PERSON_DETECTED_NORMAL` (Info log with 0 alerts for routine daytime courtyard activity)

---

## 7. Observed Testing & Example Outputs

### Automated Pytest Results
All **20 automated tests** across 6 test modules (`tests/test_telemetry_and_simulator.py`, `tests/test_video_and_vision.py`, `tests/test_detection_and_alerts.py`, `tests/test_indexing_and_search.py`, `tests/test_context_agent_and_summary.py`, and `tests/test_streamlit_app.py`) execute against isolated temporary SQLite databases with mocked external AI calls (`unittest.mock.patch`) and Streamlit `AppTest`.

Key verified behaviors include:
- Synthetic AVI extraction via OpenCV at 1.0s intervals with thumbnail creation, plus rejection of missing/corrupt/unsupported videos.
- Graceful `VLMConfigurationError` when Vision Mode lacks API keys while Demo Mode completes normally.
- Negative rule validation: a daytime worker in `Courtyard` logs `PERSON_DETECTED_NORMAL` with 0 alerts; querying `"purple helicopter"` returns `"not found"` without hallucination.
- All 11 Streamlit dashboard pages render without exceptions.

### Verified CLI Demo Output (`scripts/run_demo.py`)
Running the canonical 8-frame simulated scenario (`Standard 24-Hour Property Patrol`) produced:
- **Frames Processed:** 8 | **Events Created:** 10 | **Alerts Triggered:** 5 (1 Critical, 2 High, 2 Medium)
- **One-Sentence Summary:** *"During the monitoring session (8 frames analyzed), 4 vehicle sightings and 4 person sightings were detected, triggering 5 security alerts (1 critical, 2 high, 2 medium), primarily near Main Gate."*
- **Indexed Search Results:**
  - Truck frames: `3 -> ['frame_001', 'frame_002', 'frame_005']`
  - People frames: `4 -> ['frame_003', 'frame_006', 'frame_007', 'frame_008']`
  - Main Gate (12:00–14:00): `1 -> ['frame_001']`
  - Blue Ford F150 sightings: `3 -> ['frame_001', 'frame_002', 'frame_005']`
- **Agent Q&A (`count_object_sightings`):** Confirmed blue truck appeared in 3 frames at Main Gate (`12:00:00`), Garage (`12:15:00`), and Main Gate (`16:45:00`).

---

## 8. Assumptions, Limitations & Scalability

- **Assumptions**: Fixed property patrol waypoints; night hours configurable (`22:00–05:00`); Demo Mode parses simulated text explicitly labeled `is_simulated=True`.
- **Limitations**: Cross-frame vehicle matching currently uses normalized label + color rather than license-plate OCR or visual Re-ID embeddings; local SQLite and uploaded thumbnails do not persist across ephemeral cloud container restarts without external PostgreSQL/object storage.
- **Scalability**: Moving from prototype to multi-drone production involves: (1) Kafka/MQTT telemetry ingestion, (2) edge YOLO filtering so only key frames hit cloud VLMs, (3) Supabase PostgreSQL + `pgvector` for semantic frame search, and (4) S3/Cloudflare R2 for frame thumbnail storage.

---

## 9. AI-Assisted Development Process (Antigravity)

Google **Antigravity** accelerated development across the entire engineering lifecycle while maintaining strict engineering control and verification:
1. **Requirements Analysis**: Parsed the FlytBase PDF specification and mapped all 15 requirement groups to concrete Python modules in `docs/feature_spec.md`.
2. **Modular Scaffolding & Code Generation**: Generated the SQLAlchemy schema, SQLite FTS5 indexing service, OpenCV frame sampler, Pydantic-validated VLM/Demo analyzers, LangChain `@tool` bindings, and the 11-page Streamlit dashboard.
3. **Iterative Verification & Debugging**: Automated test execution caught subtle issues—such as the offline agent router needing dynamic noun/color extraction for unknown queries (`"purple helicopter"`), chronological midnight timestamp ordering in `sample_frames.json`, Python 3.14 `datetime.utcnow()` deprecations, and Streamlit `use_container_width` deprecations—which were resolved and re-verified with `pytest` and `AppTest`.
