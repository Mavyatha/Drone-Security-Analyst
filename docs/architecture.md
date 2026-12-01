# System Architecture & Database Design

## 1. High-Level Pipeline Architecture

The **Drone Security Analyst Agent** separates real-time ingestion, structured vision/demo parsing, deterministic rule-based alerting, indexed persistence, bounded context retrieval, and LangChain agent orchestration into clean, testable layers.

```mermaid
flowchart TD
    A["Simulated Drone Feed / Uploaded MP4-AVI Video"] --> B["Telemetry Processor & OpenCV Frame Sampler"]
    B --> C{"Analysis Mode"}
    C -->|"Demo Mode (Text)"| D1["SimulatedDemoAnalyzer (is_simulated=True)"]
    C -->|"Vision Mode (Image)"| D2["VLMFrameAnalyzer: OpenAI / Gemini / HF (is_simulated=False)"]
    D1 --> E["Pydantic Structured Output (FrameAnalysisSchema)"]
    D2 --> E
    E --> F["Event Detection Engine (7 Configurable Rules)"]
    F --> G["Security Alert Engine (Low/Medium/High/Critical)"]
    E --> H["Database Layer (SQLAlchemy: SQLite / PostgreSQL)"]
    F --> H
    G --> H
    H --> I["Frame Indexing Service (SQLite FTS5 + B-Tree Indexes)"]
    I --> J["Bounded Context Manager"]
    J --> K["LangChain AI Security Analyst Agent (6 DB Tools)"]
    H --> L["1-Sentence Session Summarizer"]
    K --> M["Streamlit 11-Page Interactive Dashboard"]
    L --> M
    G --> M
    I --> M
```

---

## 2. Module Responsibilities

| Layer | Directory | Responsibility |
|---|---|---|
| **Data Simulator** | `src/simulator/` | Loads `data/sample_frames.json` and synthesizes multi-scenario drone patrol telemetry. |
| **Telemetry Processor** | `src/telemetry/` | Validates GPS/altitude via `TelemetrySchema`, classifies night hours, restricted zones, and safe altitude bounds. |
| **Video Frame Processor** | `src/video/` | Uses OpenCV (`cv2.VideoCapture`) to sample MP4/AVI/MOV/MKV frames at configurable intervals and save JPEG thumbnails. |
| **VLM Analyzer** | `src/vision/` | Clearly separates `SimulatedDemoAnalyzer` (text parsing) from `VLMFrameAnalyzer` (OpenAI, Gemini, Hugging Face image analysis). |
| **Event Detection Engine** | `src/detection/` | Evaluates 7 security & safety rules (vehicle entry, repeated vehicle, restricted zone, loitering, night presence, main gate anomaly, altitude bounds). |
| **Security Alert Engine** | `src/alerts/` | Persists events, creates actionable alerts with severity/rule links, and handles `Open -> Acknowledged -> Resolved` workflows. |
| **Frame Indexing Service** | `src/indexing/` | Maintains SQLite FTS5 (`frames_fts` with `porter unicode61`) + relational B-tree indexes for multi-filter search. |
| **Database Layer** | `src/database/` | SQLAlchemy ORM models and repository supporting SQLite locally and PostgreSQL (e.g., Supabase) in cloud deployments. |
| **Context Management** | `src/context/` | Enforces `MAX_CONTEXT_EVENTS`, `MAX_CONTEXT_FRAMES`, and `MAX_CONTEXT_ALERTS` bounds to avoid dumping the entire DB to the LLM. |
| **LangChain Analyst Agent** | `src/agent/` | Binds 6 database-backed `@tool` functions to LangChain chat models (with offline grounded tool-router fallback). |
| **Session Summarizer** | `src/summarization/` | Produces a factual 1-sentence monitoring summary directly from stored database records. |
| **Streamlit Dashboard** | `app.py`, `src/ui/` | 11-page interactive security console with KPIs, telemetry charts/maps, alert management, FTS5 search, and AI chat. |

---

## 3. Relational & Full-Text Database Schema

```mermaid
erDiagram
    monitoring_sessions ||--o{ telemetry : contains
    monitoring_sessions ||--o{ frames : captures
    monitoring_sessions ||--o{ events : logs
    monitoring_sessions ||--o{ alerts : raises
    telemetry ||--o| frames : synchronizes
    frames ||--o{ detected_objects : extracts
    frames ||--o{ events : triggers
    events ||--o{ alerts : escalates

    monitoring_sessions {
        int id PK
        string session_id UK
        string name
        string mode
        string status
        datetime started_at
        datetime ended_at
        text summary
    }

    telemetry {
        int id PK
        string session_id FK
        string frame_id
        datetime timestamp
        float drone_lat
        float drone_lon
        float altitude_m
        string drone_status
        string location
        string camera_position
    }

    frames {
        int id PK
        string frame_id
        string session_id FK
        int telemetry_id FK
        datetime timestamp
        string location
        text description
        text activities_json
        string analysis_mode
        bool is_simulated
        string image_path
    }

    detected_objects {
        int id PK
        int frame_db_id FK
        string session_id FK
        datetime timestamp
        string object_type
        string label
        string color
        string location
    }

    events {
        int id PK
        string event_id UK
        string session_id FK
        int frame_db_id FK
        datetime timestamp
        string event_type
        string location
        string severity
        text description
    }

    alerts {
        int id PK
        string alert_id UK
        string session_id FK
        int event_db_id FK
        string frame_id
        string severity
        string status
        string triggered_rule
        datetime timestamp
        string location
    }

    agent_conversations {
        int id PK
        string session_id
        string role
        text message
        text tools_used_json
        datetime created_at
    }
```

### How Frame-by-Frame Indexing Works
1. **Relational Normalization**: When a frame is analyzed, `frames` stores the timestamp, location, description, and mode (`is_simulated`), while `detected_objects` normalizes every object (`object_type`, `label`, `color`) with composite B-tree indexes on `(object_type, color)`, `(session_id, timestamp)`, and `location`.
2. **SQLite FTS5 Virtual Table (`frames_fts`)**: After events are recorded for a frame, `FrameIndexingService.index_frame()` writes a unified document containing `description`, `location`, `objects_text`, `colors_text`, `activities_text`, and `events_text` into `frames_fts` tokenized with `porter unicode61`.
3. **Hybrid Retrieval**: `search_frames()` runs an FTS5 `MATCH` query first (getting ranked `frame_db_id` hits in sub-millisecond time), then intersects with exact SQL filters (`session_id`, `object_type`, `color`, `event_type`, `location`, `start_time..end_time`). When `DATABASE_URL` points to PostgreSQL, it transparently switches to SQLAlchemy `ILIKE` filters on the same indexed columns.
