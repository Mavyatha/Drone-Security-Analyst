"""CLI demonstration script verifying the end-to-end Drone Security Analyst pipeline."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.pipeline import SecurityPipelineService


def main() -> None:
    pipeline = SecurityPipelineService()
    print("=== Running Simulated Drone Monitoring Session ===")
    result = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    print(f"Session ID       : {result.session_id}")
    print(f"Mode             : {result.mode}")
    print(f"Frames Processed : {result.frames_processed}")
    print(f"Events Created   : {result.events_created}")
    print(f"Alerts Triggered : {result.alerts_triggered}")
    print(f"1-Line Summary   : {result.summary}\n")

    print("=== Indexed Search Demonstrations ===")
    trucks = pipeline.indexer.search_frames(object_type="truck", session_id=result.session_id)
    print(f"1) Truck frames: {len(trucks)} -> {[f['frame_id'] for f in trucks]}")

    people = pipeline.indexer.search_frames(object_type="person", session_id=result.session_id)
    print(f"2) People frames: {len(people)} -> {[f['frame_id'] for f in people]}")

    gate_noon = pipeline.indexer.search_frames(
        location="Main Gate",
        start_time=datetime(2026, 12, 1, 12, 0, 0),
        end_time=datetime(2026, 12, 1, 14, 0, 0),
        session_id=result.session_id,
    )
    print(f"3) Main Gate 12:00-14:00: {len(gate_noon)} -> {[f['frame_id'] for f in gate_noon]}")

    blue_trucks = pipeline.indexer.search_frames(
        query="Ford F150", color="blue", session_id=result.session_id
    )
    print(f"4) Blue Ford F150 sightings: {len(blue_trucks)} -> {[f['frame_id'] for f in blue_trucks]}\n")

    print("=== AI Security Analyst Agent Q&A ===")
    for q in [
        "How many times did the blue truck appear?",
        "Which alerts require attention?",
        "Summarize this monitoring session.",
    ]:
        ans = pipeline.agent.ask(q, session_id=result.session_id)
        print(f"Q: {q}\nTools: {ans.tools_used}\nA: {ans.answer}\n")


if __name__ == "__main__":
    main()
