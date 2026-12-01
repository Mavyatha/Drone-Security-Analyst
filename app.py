"""Streamlit dashboard for the Drone Security Analyst Agent."""

from __future__ import annotations

import json
from datetime import datetime, time
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

from config.settings import get_settings, reset_settings
from src.pipeline import SecurityPipelineService
from src.simulator.generator import DroneDataSimulator
from src.ui.helpers import events_to_csv_bytes, severity_badge
from src.video.processor import VideoProcessingError
from src.vision.analyzer import VLMConfigurationError


st.set_page_config(
    page_title="Drone Security Analyst Agent | FlytBase",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_pipeline() -> SecurityPipelineService:
    """Initialize and cache the backend pipeline service."""
    return SecurityPipelineService()


def _render_sidebar(pipeline: SecurityPipelineService) -> tuple[str, Optional[str]]:
    settings = get_settings()
    st.sidebar.title("🛡️ Drone Security Analyst")
    st.sidebar.caption("FlytBase Automated Property Monitoring")

    pages = [
        "Home / Overview",
        "Start Monitoring",
        "Upload Video",
        "Frame Analysis",
        "Telemetry",
        "Event Timeline",
        "Security Alerts",
        "Frame Search",
        "AI Security Analyst Chat",
        "Session Summary",
        "System Settings",
    ]
    selected_page = st.sidebar.radio("Navigation", pages, index=0)

    st.sidebar.divider()
    sessions = pipeline.repository.list_sessions(limit=50)
    session_options = {"All Sessions": None}
    for s in sessions:
        label = f"{s.name} ({s.session_id[-6:]})"
        session_options[label] = s.session_id

    chosen_label = st.sidebar.selectbox(
        "Monitoring Session Scope",
        list(session_options.keys()),
        index=0 if len(session_options) == 1 else 1,
    )
    active_session_id = session_options[chosen_label]

    st.sidebar.divider()
    vlm_status = settings.resolved_vlm_provider()
    agent_status = settings.resolved_agent_provider()
    st.sidebar.markdown("**System Mode Status**")
    st.sidebar.write(f"- **VLM (Vision Mode):** `{vlm_status}`")
    st.sidebar.write(f"- **Agent LLM:** `{agent_status}`")
    st.sidebar.write(f"- **DB Backend:** `{'SQLite + FTS5' if settings.is_sqlite else 'PostgreSQL'}`")
    if vlm_status == "unconfigured":
        st.sidebar.info("Demo Mode works offline. Add an API key in `.env` for Vision Mode.")

    return selected_page, active_session_id


def _render_overview(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Drone Security Analyst Agent — Overview")
    st.caption(
        "Automated docked-drone security monitoring: telemetry fusion, AI frame analysis, "
        "SQLite FTS5 indexing, rule-based alerts, and grounded LangChain analyst Q&A."
    )

    kpis = pipeline.repository.get_dashboard_kpis(session_id=session_id)
    cols = st.columns(5)
    cols[0].metric("Monitoring Sessions", kpis["total_sessions"])
    cols[1].metric("Indexed Frames", kpis["total_frames"])
    cols[2].metric("Detected Objects", kpis["total_objects"])
    cols[3].metric("Logged Events", kpis["total_events"])
    cols[4].metric("Open Alerts", kpis["open_alerts"], delta=f"{kpis['urgent_alerts']} urgent", delta_color="inverse")

    if kpis["total_frames"] == 0:
        st.warning(
            "No monitoring data in the database yet. Click below to run the canonical simulated patrol "
            "or navigate to **Start Monitoring** / **Upload Video**."
        )
        if st.button("Run Quick Simulated Property Patrol (Demo Mode)", type="primary"):
            res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
            st.success(
                f"Simulated session `{res.session_id}` completed: "
                f"{res.frames_processed} frames, {res.events_created} events, {res.alerts_triggered} alerts."
            )
            st.rerun()
        return

    st.subheader("Recent Security Alerts")
    alerts = pipeline.repository.search_alerts(session_id=session_id, limit=5)
    if alerts:
        alert_rows = [
            {
                "Alert ID": a.alert_id,
                "Severity": severity_badge(a.severity),
                "Status": a.status,
                "Time": a.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "Location": a.location,
                "Rule": a.triggered_rule,
                "Description": a.description,
            }
            for a in alerts
        ]
        st.dataframe(pd.DataFrame(alert_rows), width="stretch", hide_index=True)
    else:
        st.info("No security alerts triggered in the current scope.")

    st.subheader("Latest Indexed Frames")
    frames = pipeline.repository.list_frames(session_id=session_id, limit=8)
    frame_rows = [
        {
            "Frame ID": f.frame_id,
            "Timestamp": f.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "Location": f.location,
            "Mode": "Simulated Demo" if f.is_simulated else f.analysis_mode,
            "Description": f.description,
        }
        for f in frames
    ]
    st.dataframe(pd.DataFrame(frame_rows), width="stretch", hide_index=True)


def _render_start_monitoring(pipeline: SecurityPipelineService) -> None:
    st.title("Start Simulated Monitoring (Demo Mode)")
    st.info(
        "**Demo Mode Notice:** Simulated sessions process text frame descriptions paired with "
        "synthetic drone telemetry. No Vision Language Model image inference is claimed here."
    )

    scenarios = DroneDataSimulator.list_scenarios()
    chosen_scenario = st.selectbox("Select Patrol Scenario", scenarios)
    st.caption(DroneDataSimulator.get_scenario_description(chosen_scenario))

    custom_name = st.text_input(
        "Session Label (optional)",
        value=f"Demo: {chosen_scenario}",
    )

    preview_items = pipeline.simulator.generate_scenario(chosen_scenario)
    with st.expander(f"Preview Simulated Input Feed ({len(preview_items)} frames)"):
        preview_df = pd.DataFrame(
            [
                {
                    "Frame ID": item.frame_id,
                    "Timestamp": item.timestamp.isoformat(),
                    "Location": item.location,
                    "Altitude (m)": item.altitude_m,
                    "Status": item.drone_status,
                    "Simulated Description": item.description,
                }
                for item in preview_items
            ]
        )
        st.dataframe(preview_df, width="stretch", hide_index=True)

    if st.button("Start Simulated Monitoring Session", type="primary"):
        with st.spinner("Ingesting telemetry, analyzing simulated frames, running alert rules, and indexing..."):
            res = pipeline.run_simulated_session(
                scenario_name=chosen_scenario,
                session_name=custom_name.strip() or None,
            )
        st.success(
            f"Completed session `{res.session_id}` — "
            f"**{res.frames_processed}** frames processed, "
            f"**{res.events_created}** events logged, "
            f"**{res.alerts_triggered}** security alerts triggered."
        )
        st.markdown(f"**One-Sentence Summary:** {res.summary}")


def _render_upload_video(pipeline: SecurityPipelineService) -> None:
    st.title("Upload Video (Vision Mode)")
    settings = get_settings()
    vlm_provider = settings.resolved_vlm_provider()

    st.info(
        "**Vision Mode:** Extracts real image frames from uploaded MP4/AVI/MOV/MKV videos using OpenCV "
        "and sends sampled frames to a configured Vision Language Model."
    )

    if vlm_provider == "unconfigured":
        st.warning(
            "No VLM API key is configured (`OPENAI_API_KEY`, `GOOGLE_API_KEY`, or `HUGGINGFACEHUB_API_TOKEN`). "
            "Add a key to `.env` (or Streamlit Secrets) to analyze real videos with a VLM, or use **Start Monitoring** for offline Demo Mode."
        )

    uploaded = st.file_uploader("Choose a drone video file", type=["mp4", "avi", "mov", "mkv"])
    col1, col2, col3 = st.columns(3)
    location = col1.text_input("Monitored Location", value="Main Gate")
    camera_pos = col2.text_input("Camera Position", value="Drone-Gimbal-Front")
    interval_sec = col3.number_input(
        "Frame Sampling Interval (sec)",
        min_value=0.5,
        max_value=60.0,
        value=float(settings.frame_sample_interval_sec),
        step=0.5,
    )
    max_frames = st.slider(
        "Max Frames to Extract",
        min_value=1,
        max_value=60,
        value=min(15, int(settings.max_frames_per_video)),
    )
    session_name = st.text_input("Video Session Name (optional)", value="")

    if uploaded is not None:
        if st.button("Extract Frames & Run VLM Analysis", type="primary"):
            settings.ensure_directories()
            dest = settings.upload_dir / uploaded.name
            dest.write_bytes(uploaded.getbuffer())
            try:
                with st.spinner("Extracting frames with OpenCV and running VLM analysis..."):
                    res = pipeline.run_video_vision_session(
                        video_path=dest,
                        monitored_location=location,
                        camera_position=camera_pos,
                        sample_interval_sec=float(interval_sec),
                        max_frames=int(max_frames),
                        session_name=session_name.strip() or None,
                    )
                st.success(
                    f"Video session `{res.session_id}` completed: "
                    f"{res.frames_processed} frames analyzed, {res.events_created} events, {res.alerts_triggered} alerts."
                )
                st.markdown(f"**Summary:** {res.summary}")
            except VLMConfigurationError as exc:
                st.error(f"Vision Model Configuration Required: {exc}")
            except VideoProcessingError as exc:
                st.error(f"Video Processing Error: {exc}")
            except Exception as exc:
                st.error(f"Vision pipeline failed: {exc}")


def _render_frame_analysis(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Frame Analysis & Indexed Records")
    frames = pipeline.repository.list_frames(session_id=session_id, limit=100)
    if not frames:
        st.info("No frames available in the selected session scope.")
        return

    for frame in frames:
        badge = "SIMULATED DEMO" if frame.is_simulated else frame.analysis_mode.upper()
        header = f"{frame.frame_id} | {frame.timestamp.strftime('%Y-%m-%d %H:%M:%S')} | {frame.location} | [{badge}]"
        with st.expander(header, expanded=False):
            left, right = st.columns([1, 2])
            with left:
                if frame.image_path and Path(frame.image_path).exists():
                    st.image(frame.image_path, caption=frame.frame_id, width="stretch")
                else:
                    st.caption("Simulated text frame (no image file).")
                if frame.telemetry:
                    st.markdown(
                        f"**Telemetry:** Alt `{frame.telemetry.altitude_m}m` | "
                        f"Status `{frame.telemetry.drone_status}` | "
                        f"GPS `({frame.telemetry.drone_lat}, {frame.telemetry.drone_lon})`"
                    )
            with right:
                st.markdown(f"**Description:** {frame.description}")
                st.markdown("**Structured Objects:**")
                objs = [
                    {
                        "type": o.object_type,
                        "description": o.description,
                        "color": o.color,
                        "attributes": json.loads(o.attributes_json or "{}"),
                    }
                    for o in frame.detected_objects
                ]
                st.json(objs)
                st.markdown(f"**Activities:** {json.loads(frame.activities_json or '[]')}")
                if frame.events:
                    st.markdown("**Linked Events:**")
                    for ev in frame.events:
                        st.write(f"- [{ev.severity}] `{ev.event_type}`: {ev.description}")


def _render_telemetry(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Drone Telemetry Monitor")
    settings = get_settings()
    records = pipeline.repository.list_telemetry(session_id=session_id, limit=250)
    if not records:
        st.info("No telemetry records found for the selected session.")
        return

    df = pd.DataFrame(
        [
            {
                "Timestamp": r.timestamp,
                "Frame ID": r.frame_id,
                "Location": r.location,
                "Altitude (m)": r.altitude_m,
                "Latitude": r.drone_lat,
                "Longitude": r.drone_lon,
                "Status": r.drone_status,
                "Camera": r.camera_position,
            }
            for r in records
        ]
    )

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Altitude Profile (m)")
        st.caption(
            f"Configured Safe Bounds: {settings.min_altitude_meters:.0f}m – {settings.max_altitude_meters:.0f}m"
        )
        chart_df = df.set_index("Timestamp")[["Altitude (m)"]]
        st.line_chart(chart_df)
    with c2:
        st.subheader("Drone GPS Patrol Coordinates")
        map_df = df.rename(columns={"Latitude": "lat", "Longitude": "lon"})[["lat", "lon"]]
        st.map(map_df)

    st.subheader("Telemetry Log")
    st.dataframe(df, width="stretch", hide_index=True)


def _render_event_timeline(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Contextual Event Timeline")
    events = pipeline.repository.search_events(session_id=session_id, limit=250)
    if not events:
        st.info("No events logged yet.")
        return

    col1, col2 = st.columns(2)
    sev_filter = col1.multiselect(
        "Filter by Severity",
        ["Info", "Low", "Medium", "High", "Critical"],
        default=[],
    )
    loc_filter = col2.text_input("Filter by Location", value="")

    filtered = [
        ev
        for ev in events
        if (not sev_filter or ev.severity in sev_filter)
        and (not loc_filter.strip() or loc_filter.strip().lower() in ev.location.lower())
    ]

    if not filtered:
        st.warning("No events match the active filters.")
        return

    df = pd.DataFrame(
        [
            {
                "Event ID": ev.event_id,
                "Timestamp": ev.timestamp,
                "Frame ID": ev.frame_id,
                "Event Type": ev.event_type,
                "Severity": ev.severity,
                "Location": ev.location,
                "Description": ev.description,
            }
            for ev in filtered
        ]
    )

    st.subheader("Events Over Time")
    timeline_counts = df.groupby(["Location", "Severity"]).size().unstack(fill_value=0)
    st.bar_chart(timeline_counts)

    st.download_button(
        label="Download Event Logs (CSV)",
        data=events_to_csv_bytes(filtered),
        file_name="drone_security_events.csv",
        mime="text/csv",
    )
    st.dataframe(df, width="stretch", hide_index=True)


def _render_security_alerts(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Security Alerts Console")
    col1, col2 = st.columns(2)
    status_filter = col1.selectbox("Status Filter", ["All", "Open", "Acknowledged", "Resolved"])
    sev_filter = col2.selectbox("Severity Filter", ["All", "Critical", "High", "Medium", "Low"])

    alerts = pipeline.repository.search_alerts(
        session_id=session_id,
        status=None if status_filter == "All" else status_filter,
        severity=None if sev_filter == "All" else sev_filter,
        limit=100,
    )
    if not alerts:
        st.success("No matching security alerts.")
        return

    for al in alerts:
        with st.container(border=True):
            top_l, top_r = st.columns([3, 1])
            with top_l:
                st.markdown(
                    f"### {severity_badge(al.severity)} — `{al.event_type}` ({al.status})"
                )
                st.write(f"**Description:** {al.description}")
                st.caption(
                    f"Alert ID: `{al.alert_id}` | Frame: `{al.frame_id}` | "
                    f"Location: **{al.location}** | Time: `{al.timestamp.isoformat()}` | "
                    f"Rule: `{al.triggered_rule}`"
                )
                if al.operator_notes:
                    st.info(f"Operator Notes: {al.operator_notes}")
            with top_r:
                notes = st.text_input("Notes", key=f"note_{al.alert_id}", placeholder="Optional note")
                if al.status == "Open":
                    if st.button("Acknowledge", key=f"ack_{al.alert_id}", width="stretch"):
                        pipeline.alert_engine.acknowledge_alert(al.alert_id, notes=notes or None)
                        st.rerun()
                if al.status != "Resolved":
                    if st.button("Mark Resolved", key=f"res_{al.alert_id}", type="primary", width="stretch"):
                        pipeline.alert_engine.resolve_alert(al.alert_id, notes=notes or None)
                        st.rerun()


def _render_frame_search(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Frame-by-Frame Index Search (SQLite FTS5 + SQL)")
    st.caption("Query indexed frame descriptions, detected objects, colors, activities, locations, and timestamps.")

    st.markdown("**Quick Assignment Demo Queries:**")
    q_cols = st.columns(4)
    preset = None
    if q_cols[0].button("Show all truck events"):
        preset = {"object_type": "truck"}
    if q_cols[1].button("Find frames with people"):
        preset = {"object_type": "person"}
    if q_cols[2].button("Main gate (12:00–14:00)"):
        preset = {"location": "Main Gate", "start_hour": 12, "end_hour": 14}
    if q_cols[3].button("Blue truck sightings"):
        preset = {"object_type": "truck", "color": "blue"}

    c1, c2, c3 = st.columns(3)
    query_text = c1.text_input("Full-Text Search (FTS5)", value="")
    obj_type = c2.text_input("Object Type", value=preset.get("object_type", "") if preset else "")
    color = c3.text_input("Object Color", value=preset.get("color", "") if preset else "")

    c4, c5, c6 = st.columns(3)
    location = c4.text_input("Location", value=preset.get("location", "") if preset else "")
    event_type = c5.text_input("Event Type", value="")
    use_time_range = c6.checkbox(
        "Filter by Time Window",
        value=bool(preset and "start_hour" in preset),
    )

    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None
    if use_time_range:
        t_col1, t_col2, t_col3 = st.columns(3)
        target_date = t_col1.date_input("Date", value=datetime(2026, 12, 1).date())
        start_t = t_col2.time_input(
            "Start Time",
            value=time(preset.get("start_hour", 0), 0) if preset else time(0, 0),
        )
        end_t = t_col3.time_input(
            "End Time",
            value=time(preset.get("end_hour", 23), 59) if preset else time(23, 59),
        )
        start_dt = datetime.combine(target_date, start_t)
        end_dt = datetime.combine(target_date, end_t)

    results = pipeline.indexer.search_frames(
        query=query_text or None,
        object_type=obj_type or None,
        color=color or None,
        event_type=event_type or None,
        location=location or None,
        session_id=session_id,
        start_time=start_dt,
        end_time=end_dt,
        limit=50,
    )

    st.subheader(f"Search Results ({len(results)} frame(s))")
    if not results:
        st.info("No indexed frames matched your search criteria.")
        return

    for fr in results:
        with st.container(border=True):
            st.markdown(
                f"**{fr['frame_id']}** | `{fr['timestamp']}` | **{fr['location']}** "
                f"| Mode: `{'Simulated' if fr['is_simulated'] else fr['analysis_mode']}`"
            )
            st.write(fr["description"])
            obj_badges = ", ".join(
                f"{o['description']} ({o['type']})" for o in fr["objects"]
            ) or "None"
            st.caption(f"Objects: {obj_badges} | Activities: {', '.join(fr['activities'])}")
            if fr["events"]:
                ev_str = "; ".join(f"[{e['severity']}] {e['event_type']}" for e in fr["events"])
                st.caption(f"Events: {ev_str}")


def _render_ai_chat(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("AI Security Analyst Chat (LangChain + Bounded Context)")
    st.caption(
        "Ask questions about detected objects, sightings, timestamps, alerts, and session summaries. "
        "All answers are strictly grounded in database tool outputs."
    )

    sample_questions = [
        "What objects were detected today?",
        "How many times did the blue truck appear?",
        "When was the person detected near the main gate?",
        "Show suspicious events.",
        "Summarize this monitoring session.",
        "Which alerts require attention?",
    ]
    st.markdown("**Sample Questions:**")
    btn_cols = st.columns(3)
    clicked_q: Optional[str] = None
    for idx, q in enumerate(sample_questions):
        if btn_cols[idx % 3].button(q, key=f"sample_q_{idx}", width="stretch"):
            clicked_q = q

    history = pipeline.repository.list_agent_messages(session_id=session_id, limit=30)
    for msg in history:
        with st.chat_message(msg.role):
            st.markdown(msg.message)
            tools = json.loads(msg.tools_used_json or "[]")
            if tools and msg.role == "assistant":
                st.caption(f"Tools executed: `{', '.join(tools)}`")

    user_input = st.chat_input("Ask the Drone Security Analyst Agent...")
    prompt = clicked_q or user_input
    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Querying indexed database and analyzing context..."):
                reply = pipeline.agent.ask(question=prompt, session_id=session_id)
            st.markdown(reply.answer)
            st.caption(
                f"Provider: `{reply.provider_used}` | Tools executed: `{', '.join(reply.tools_used) or 'none'}`"
            )
        st.rerun()


def _render_session_summary(pipeline: SecurityPipelineService, session_id: Optional[str]) -> None:
    st.title("Monitoring Session Summary")
    breakdown = pipeline.summarizer.get_detailed_breakdown(session_id=session_id)

    st.subheader("One-Sentence Executive Summary")
    st.success(breakdown["summary"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Frames Analyzed", breakdown["frame_count"])
    c2.metric("Object Detections", breakdown["object_detection_count"])
    c3.metric("Events Logged", breakdown["event_count"])
    c4.metric("Security Alerts", breakdown["alert_count"])

    st.subheader("Breakdown Details")
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("**Alerts by Severity**")
        st.json(breakdown["alerts_by_severity"])
    with col_r:
        st.markdown("**Alerts by Status**")
        st.json(breakdown["alerts_by_status"])

    st.markdown(f"**Locations Monitored:** {', '.join(breakdown['locations_monitored']) or 'None'}")


def _render_settings(pipeline: SecurityPipelineService) -> None:
    st.title("System Settings & Configuration")
    settings = get_settings()

    st.subheader("Active AI & Database Configuration")
    st.json(
        {
            "database_backend": "SQLite + FTS5" if settings.is_sqlite else "PostgreSQL",
            "vlm_provider_preference": settings.vlm_provider,
            "resolved_vlm_provider": settings.resolved_vlm_provider(),
            "agent_provider_preference": settings.agent_provider,
            "resolved_agent_provider": settings.resolved_agent_provider(),
            "openai_key_configured": bool(settings.openai_api_key.strip()),
            "google_key_configured": bool(settings.google_api_key.strip()),
            "huggingface_token_configured": bool(settings.huggingfacehub_api_token.strip()),
        }
    )

    st.subheader("Security Rule Thresholds (Runtime)")
    with st.form("rule_settings_form"):
        restricted = st.text_input("Restricted Zones (comma-separated)", value=settings.restricted_zones_raw)
        night_start = st.number_input("Night Start Hour (0–23)", min_value=0, max_value=23, value=settings.night_start_hour)
        night_end = st.number_input("Night End Hour (0–23)", min_value=0, max_value=23, value=settings.night_end_hour)
        loiter_thresh = st.number_input("Loitering Threshold Count", min_value=1, max_value=20, value=settings.loitering_threshold_count)
        rep_veh_thresh = st.number_input("Repeated Vehicle Threshold", min_value=1, max_value=20, value=settings.repeated_vehicle_threshold)
        min_alt = st.number_input("Min Safe Altitude (m)", min_value=0.0, max_value=500.0, value=float(settings.min_altitude_meters))
        max_alt = st.number_input("Max Safe Altitude (m)", min_value=1.0, max_value=1000.0, value=float(settings.max_altitude_meters))
        submitted = st.form_submit_button("Apply Runtime Settings")
        if submitted:
            settings.restricted_zones_raw = restricted
            settings.night_start_hour = int(night_start)
            settings.night_end_hour = int(night_end)
            settings.loitering_threshold_count = int(loiter_thresh)
            settings.repeated_vehicle_threshold = int(rep_veh_thresh)
            settings.min_altitude_meters = float(min_alt)
            settings.max_altitude_meters = float(max_alt)
            st.success("Runtime detection thresholds updated for this application process.")

    if st.button("Reload Settings from Environment"):
        reset_settings()
        st.cache_resource.clear()
        st.rerun()


def main() -> None:
    pipeline = get_pipeline()
    page, session_id = _render_sidebar(pipeline)

    if page == "Home / Overview":
        _render_overview(pipeline, session_id)
    elif page == "Start Monitoring":
        _render_start_monitoring(pipeline)
    elif page == "Upload Video":
        _render_upload_video(pipeline)
    elif page == "Frame Analysis":
        _render_frame_analysis(pipeline, session_id)
    elif page == "Telemetry":
        _render_telemetry(pipeline, session_id)
    elif page == "Event Timeline":
        _render_event_timeline(pipeline, session_id)
    elif page == "Security Alerts":
        _render_security_alerts(pipeline, session_id)
    elif page == "Frame Search":
        _render_frame_search(pipeline, session_id)
    elif page == "AI Security Analyst Chat":
        _render_ai_chat(pipeline, session_id)
    elif page == "Session Summary":
        _render_session_summary(pipeline, session_id)
    elif page == "System Settings":
        _render_settings(pipeline)


if __name__ == "__main__":
    main()
