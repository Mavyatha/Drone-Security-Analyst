# Testing & QA Documentation

## 1. Testing Philosophy

Automated tests use **Pytest** with isolated temporary SQLite databases (`tmp_path` fixture in `tests/conftest.py`) and **zero external API calls**. Any OpenAI/LangChain LLM calls are mocked via `unittest.mock.patch` so the entire suite runs deterministically offline in under 5 seconds.

---

## 2. Test Coverage Matrix

| Test File | Scope | Positive Cases | Negative / Edge Cases |
|---|---|---|---|
| `tests/test_telemetry_and_simulator.py` | Simulator & Telemetry | Load 8 canonical simulated frames; night-hour, restricted-zone, and above-max altitude enrichment | Out-of-bounds GPS latitude rejected by Pydantic `ValidationError` |
| `tests/test_video_and_vision.py` | OpenCV Video & VLM | Synthetic AVI generation & interval sampling; thumbnail creation; mocked OpenAI Vision VLM pipeline + repeated vehicle alert | Missing/corrupt/unsupported video raises `VideoProcessingError`; missing API keys raise `VLMConfigurationError` while Demo Mode still succeeds; empty description & invalid mode rejected |
| `tests/test_detection_and_alerts.py` | Event Rules & Alert Engine | Blue Ford F150 logged & repeated sightings trigger `REPEATED_VEHICLE_SIGHTING`; midnight gate loitering triggers `Critical` alert; restricted zone + low altitude alerts; `Open -> Acknowledged -> Resolved` lifecycle | Routine daytime worker in `Courtyard` logs `PERSON_DETECTED_NORMAL` with **0 alerts** (no false-positive restricted-zone alert) |
| `tests/test_indexing_and_search.py` | SQLite FTS5 & SQL Search | `"truck"`, `"people"`, `"Main Gate"` between `12:00–14:00`, `"Ford F150"` + `"blue"`, `event_type="PERSON_LOITERING"` | Non-existent query (`"yellow helicopter"`) returns `[]` cleanly |
| `tests/test_context_agent_and_summary.py` | Context, Agent & Summarizer | Bounded `ContextManager` limits respected; grounded agent answers for sightings, objects, open alerts; mocked LangChain `.bind_tools()` loop; 1-sentence summary counts | Non-existent object query (`"purple helicopter"`) returns explicit `"not found"` (no hallucination); empty session summary handled cleanly |

---

## 3. Running the Test Suite

```powershell
.\.venv\Scripts\pytest.exe -v
```
