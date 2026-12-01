# Demo Video Script & Voiceover Outline

**Target Length:** 4–6 minutes (single continuous screen recording or chaptered clips with clear voiceover explaining every module and design choice).

---

## Scene 1: Application Startup & Overview (0:00 – 0:45)
- **Screen Action**:
  - Show terminal running `.\.venv\Scripts\streamlit.exe run app.py`.
  - Show **Home / Overview** page in the browser, highlighting the sidebar mode status (`VLM`, `Agent LLM`, `DB Backend: SQLite + FTS5`) and KPI cards.
- **Voiceover**:
  > "Hello, I'm presenting the **Drone Security Analyst Agent**, built for the FlytBase AI Engineer assignment. The system connects simulated or real drone video feeds with telemetry, structured AI frame analysis, rule-based security alerts, SQLite FTS5 frame indexing, and a grounded LangChain Security Analyst Agent. Notice in the sidebar that Demo Mode runs completely offline with SQLite FTS5, while Vision Mode supports OpenAI, Gemini, or Hugging Face VLMs via environment variables."

## Scene 2: Simulated Monitoring & Telemetry Processing (0:45 – 1:35)
- **Screen Action**:
  - Navigate to **Start Monitoring**.
  - Preview the 8 simulated frames (`Blue Ford F150 near main gate`, `Two people walking near garage`, `Restricted zone`, `Midnight gate loitering`).
  - Click **Start Simulated Monitoring Session** and show the completion banner + 1-sentence summary.
  - Navigate to **Telemetry** to show the altitude chart and GPS patrol map.
- **Voiceover**:
  > "First, let's start a simulated monitoring session. These descriptions are explicitly marked as simulated demo inputs—we never claim a Vision Language Model analyzed pixels when running text simulation. As each frame arrives, the Telemetry Processor validates GPS coordinates, altitude bounds, night-hour status, and zone classification, then passes the data into the detection and indexing pipeline."

## Scene 3: Real Video Processing & VLM Frame Analysis (1:35 – 2:20)
- **Screen Action**:
  - Navigate to **Upload Video**, show configurable sampling interval (`2.0s`), max frames, and supported formats (`MP4`, `AVI`).
  - Show how missing API keys display a clean configuration warning without crashing Demo Mode (or demonstrate uploading a short test clip if an API key is set).
  - Navigate to **Frame Analysis** and expand `frame_001` and `frame_008` to show structured Pydantic JSON (`objects`, `color`, `activities`, `telemetry`).
- **Voiceover**:
  > "For real drone footage, the Upload Video tab uses OpenCV to sample frames at a configurable interval rather than processing every redundant frame, saving JPEG thumbnails and calling a Vision Language Model to return Pydantic-validated JSON. Every analyzed frame is stored with its extracted objects, colors, activities, and synchronized telemetry."

## Scene 4: Event Detection & Security Alerts (2:20 – 3:10)
- **Screen Action**:
  - Navigate to **Event Timeline**, show the bar chart and CSV download button. Point out `PERSON_DETECTED_NORMAL` in the Courtyard (no alert) vs. `REPEATED_VEHICLE_SIGHTING`, `RESTRICTED_ZONE_INTRUSION`, and `PERSON_LOITERING` at `00:01`.
  - Navigate to **Security Alerts**, add an operator note, and click **Acknowledge** and **Mark Resolved** on an alert.
- **Voiceover**:
  > "Our Event Detection Engine avoids alert fatigue: routine daytime movement in the Courtyard is logged as an Info event with zero alerts. However, repeated sightings of the Blue Ford F150, entry into a Restricted Zone, and a person loitering at the Main Gate at 00:01 automatically trigger Medium, High, and Critical alerts. Operators can acknowledge and resolve alerts directly in the console."

## Scene 5: Frame-by-Frame Indexing & Search (3:10 – 3:55)
- **Screen Action**:
  - Navigate to **Frame Search**.
  - Click the preset demo queries: **Show all truck events**, **Find frames with people**, **Main gate (12:00–14:00)**, and **Blue truck sightings**.
- **Voiceover**:
  > "For the cross-domain requirement, every frame is indexed into relational tables plus a SQLite FTS5 virtual table using the Porter tokenizer. We can instantly query all truck events, all frames containing people, events at the Main Gate between 12:00 and 14:00, or every sighting of the blue Ford F150."

## Scene 6: Bounded Context, LangChain AI Analyst & 1-Sentence Summary (3:55 – 4:50)
- **Screen Action**:
  - Navigate to **AI Security Analyst Chat**.
  - Click *"How many times did the blue truck appear?"*, *"Which alerts require attention?"*, and type a negative test question: *"How many times did a purple helicopter appear?"*
  - Point out the `Tools executed` caption under each reply.
  - Navigate to **Session Summary** to show the 1-sentence executive summary and breakdown.
- **Voiceover**:
  > "In the AI Security Analyst Chat, our Context Manager passes a bounded snapshot of recent events, alerts, and FTS5-relevant frames instead of dumping the whole database. The LangChain agent invokes database tools like `count_object_sightings` and `search_alerts` before answering, so it never hallucinates—as shown when asking about a purple helicopter, where it honestly reports not found. Finally, the Session Summary page provides a factual one-sentence summary generated directly from stored records."

## Scene 7: Testing & Deployment Readiness (4:50 – 5:20)
- **Screen Action**:
  - Briefly show terminal running `.\.venv\Scripts\pytest.exe -v` (all tests passing) and `docs/deployment.md` / `.streamlit/config.toml`.
- **Voiceover**:
  > "All 20 unit, integration, and Streamlit UI tests pass using isolated SQLite databases and mocked VLM/LLM calls. The repository is configured with `.gitignore`, `requirements.txt`, and PostgreSQL portability for deployment on Streamlit Community Cloud. Thank you for watching!"
