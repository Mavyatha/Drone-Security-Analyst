"""LangChain AI Security Analyst Agent with strict database grounding and offline tool-routing fallback."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from config.settings import Settings, get_settings
from src.agent.tools import build_analyst_tools
from src.context.manager import ContextManager
from src.database.repository import SecurityRepository
from src.indexing.service import FrameIndexingService
from src.summarization.summarizer import SessionSummarizer


@dataclass
class AgentResponse:
    """Structured response returned by SecurityAnalystAgent."""

    answer: str
    tools_used: List[str] = field(default_factory=list)
    provider_used: str = "rule_based"
    grounded: bool = True


class SecurityAnalystAgent:
    """LangChain tool-calling security analyst that answers strictly from database records."""

    SYSTEM_PROMPT = (
        "You are the FlytBase Drone Security Analyst Agent. "
        "You MUST answer user questions ONLY using facts retrieved via your database tools "
        "(search_frames, search_events, search_alerts, retrieve_telemetry, count_object_sightings, summarize_session).\n"
        "Strict rules:\n"
        "1. Always call one or more tools before answering any question about objects, sightings, events, alerts, telemetry, or summaries.\n"
        "2. NEVER invent events, timestamps, locations, frame IDs, or object counts.\n"
        "3. If the tools return found=false or empty records, clearly state that the requested information was not found in the database.\n"
        "4. Include exact timestamps, locations, frame IDs, and alert severities when reporting findings.\n"
        "5. Provide concise, actionable security recommendations when open/high alerts are present."
    )

    def __init__(
        self,
        repository: SecurityRepository,
        indexer: FrameIndexingService,
        context_manager: ContextManager,
        summarizer: SessionSummarizer,
        settings: Optional[Settings] = None,
    ) -> None:
        self.repository = repository
        self.indexer = indexer
        self.context_manager = context_manager
        self.summarizer = summarizer
        self.settings = settings or get_settings()

    def ask(
        self,
        question: str,
        session_id: Optional[str] = None,
        provider_override: Optional[str] = None,
        persist_history: bool = True,
    ) -> AgentResponse:
        """Answer a security analyst question grounded in database records."""
        if not question or not question.strip():
            return AgentResponse(
                answer="Please enter a specific security question about frames, objects, events, alerts, or telemetry.",
                tools_used=[],
                provider_used="validation",
            )

        clean_q = question.strip()
        if persist_history:
            self.repository.save_agent_message(
                role="user",
                message=clean_q,
                session_id=session_id,
            )

        provider = (provider_override or self.settings.resolved_agent_provider()).lower()
        tools = build_analyst_tools(
            repository=self.repository,
            indexer=self.indexer,
            summarizer=self.summarizer,
            default_session_id=session_id,
        )

        if provider in {"openai", "gemini"}:
            try:
                response = self._run_langchain_llm(
                    question=clean_q,
                    session_id=session_id,
                    provider=provider,
                    tools=tools,
                )
            except Exception:
                # Safe deterministic fallback if remote LLM call fails
                response = self._run_grounded_tool_router(
                    question=clean_q,
                    session_id=session_id,
                    tools=tools,
                )
        else:
            response = self._run_grounded_tool_router(
                question=clean_q,
                session_id=session_id,
                tools=tools,
            )

        if persist_history:
            self.repository.save_agent_message(
                role="assistant",
                message=response.answer,
                session_id=session_id,
                tools_used=response.tools_used,
            )
        return response

    def _run_langchain_llm(
        self,
        question: str,
        session_id: Optional[str],
        provider: str,
        tools: List[Any],
    ) -> AgentResponse:
        """Execute LangChain tool-calling loop with bounded ContextManager prompt."""
        if provider == "openai":
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(
                model=self.settings.openai_chat_model,
                api_key=self.settings.openai_api_key,
                temperature=0.0,
            )
        elif provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(
                model=self.settings.gemini_chat_model,
                google_api_key=self.settings.google_api_key,
                temperature=0.0,
            )
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")

        context_snapshot = self.context_manager.build_context(
            session_id=session_id,
            query=question,
        )
        llm_with_tools = llm.bind_tools(tools)
        tool_map = {t.name: t for t in tools}

        messages: List[BaseMessage] = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Bounded Session Context:\n{context_snapshot.to_prompt_text()}\n\n"
                    f"Operator Question: {question}"
                )
            ),
        ]

        tools_used: List[str] = []
        for _ in range(4):
            ai_msg: AIMessage = llm_with_tools.invoke(messages)
            messages.append(ai_msg)
            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                content = ai_msg.content if isinstance(ai_msg.content, str) else str(ai_msg.content)
                return AgentResponse(
                    answer=content.strip(),
                    tools_used=tools_used,
                    provider_used=f"langchain_{provider}",
                    grounded=True,
                )

            for call in tool_calls:
                t_name = call["name"]
                t_args = call.get("args", {})
                tools_used.append(t_name)
                tool_fn = tool_map.get(t_name)
                output = tool_fn.invoke(t_args) if tool_fn else json.dumps({"error": f"Unknown tool {t_name}"})
                messages.append(
                    ToolMessage(content=str(output), tool_call_id=call.get("id", t_name))
                )

        # Final synthesis pass if max tool steps reached
        final_msg = llm.invoke(messages)
        content = final_msg.content if isinstance(final_msg.content, str) else str(final_msg.content)
        return AgentResponse(
            answer=content.strip(),
            tools_used=tools_used,
            provider_used=f"langchain_{provider}",
            grounded=True,
        )

    def _run_grounded_tool_router(
        self,
        question: str,
        session_id: Optional[str],
        tools: List[Any],
    ) -> AgentResponse:
        """Deterministic, database-backed LangChain tool router for offline/no-key mode."""
        tool_map = {t.name: t for t in tools}
        q_lower = question.lower()
        tools_used: List[str] = []

        # Extract optional color/object/location filters from question
        color = None
        for c in (
            "blue", "red", "white", "black", "silver", "gray", "grey",
            "green", "yellow", "purple", "pink", "orange", "brown",
        ):
            if re.search(rf"\b{c}\b", q_lower):
                color = "gray" if c == "grey" else c
                break

        location = None
        for loc in ("main gate", "garage", "restricted zone", "back fence", "courtyard", "loading dock"):
            if loc in q_lower:
                location = loc.title()
                break

        # 1. Session summary intent
        if "summarize" in q_lower or "summary" in q_lower:
            tools_used.append("summarize_session")
            data = json.loads(tool_map["summarize_session"].invoke({"session_id": session_id}))
            if data["frame_count"] == 0:
                return AgentResponse(
                    answer="No monitoring frames or events were found in the database for this session.",
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )
            return AgentResponse(
                answer=(
                    f"{data['summary']}\n\n"
                    f"- **Frames Analyzed:** {data['frame_count']}\n"
                    f"- **Events Logged:** {data['event_count']}\n"
                    f"- **Alerts:** {data['alert_count']} ({data['alerts_by_status']})\n"
                    f"- **Locations:** {', '.join(data['locations_monitored'])}"
                ),
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        # 2. Alerts intent
        if "alert" in q_lower or "attention" in q_lower or "suspicious" in q_lower:
            tools_used.append("search_alerts")
            status_filter = "Open" if "attention" in q_lower or "open" in q_lower else None
            data = json.loads(
                tool_map["search_alerts"].invoke(
                    {"status": status_filter, "location": location, "session_id": session_id}
                )
            )
            if not data["found"] and "suspicious" in q_lower:
                tools_used.append("search_events")
                ev_data = json.loads(
                    tool_map["search_events"].invoke({"location": location, "session_id": session_id})
                )
                suspicious = [
                    e for e in ev_data.get("events", [])
                    if e["severity"] in {"Medium", "High", "Critical"}
                ]
                if not suspicious:
                    return AgentResponse(
                        answer="No suspicious events or alerts were found in the database.",
                        tools_used=tools_used,
                        provider_used="langchain_tool_router",
                    )
                lines = ["**Suspicious Events Found:**"]
                for ev in suspicious:
                    lines.append(
                        f"- [{ev['severity']}] `{ev['frame_id']}` at **{ev['location']}** ({ev['timestamp']}): {ev['description']}"
                    )
                return AgentResponse(
                    answer="\n".join(lines),
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )

            if not data["found"]:
                return AgentResponse(
                    answer="No matching security alerts were found in the database.",
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )
            lines = [f"**Security Alerts Found ({data['count']}):**"]
            for al in data["alerts"]:
                lines.append(
                    f"- **{al['alert_id']}** [{al['severity']} | {al['status']}] at **{al['location']}** "
                    f"({al['timestamp']}, `{al['frame_id']}`): {al['description']}"
                )
            lines.append("\n**Recommendation:** Review and acknowledge open High/Critical alerts near restricted or entry zones.")
            return AgentResponse(
                answer="\n".join(lines),
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        # 3. Telemetry intent
        if "telemetry" in q_lower or "altitude" in q_lower or "gps" in q_lower or "coordinate" in q_lower:
            tools_used.append("retrieve_telemetry")
            data = json.loads(
                tool_map["retrieve_telemetry"].invoke({"location": location, "session_id": session_id})
            )
            if not data["found"]:
                return AgentResponse(
                    answer="No matching drone telemetry records were found in the database.",
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )
            lines = [f"**Drone Telemetry Records ({data['count']}):**"]
            for t in data["telemetry"][:10]:
                lines.append(
                    f"- `{t['frame_id']}` ({t['timestamp']}) at **{t['location']}** | Alt: {t['altitude_m']}m | "
                    f"GPS: ({t['drone_lat']}, {t['drone_lon']}) | Status: `{t['drone_status']}` | Camera: {t['camera_position']}"
                )
            return AgentResponse(
                answer="\n".join(lines),
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        # 4. Counting object sightings ("how many times...")
        if "how many" in q_lower or "count" in q_lower or "appear" in q_lower:
            obj_query = None
            for candidate in ("f150", "ford f150", "truck", "sedan", "car", "vehicle", "person", "people"):
                if candidate in q_lower:
                    obj_query = "person" if candidate == "people" else candidate
                    break
            if obj_query is None:
                stop_words = {
                    "how", "many", "times", "did", "does", "the", "a", "an", "appear",
                    "appeared", "count", "sightings", "were", "was", "there", "in", "today",
                    "session", "video", "seen", "detected", "show", "any",
                }
                if color:
                    stop_words.add(color)
                remaining = [
                    w for w in re.findall(r"[a-zA-Z0-9]+", q_lower)
                    if w not in stop_words and len(w) > 2
                ]
                if remaining:
                    obj_query = remaining[-1]
            tools_used.append("count_object_sightings")
            data = json.loads(
                tool_map["count_object_sightings"].invoke(
                    {"object_query": obj_query, "color": color, "session_id": session_id}
                )
            )
            if not data["found"]:
                return AgentResponse(
                    answer="That object was not found in the database for the selected scope.",
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )
            desc_parts = [p for p in [color, obj_query or "object"] if p]
            label = " ".join(desc_parts)
            lines = [
                f"**{label}** appeared in **{data['distinct_frame_sightings']}** frame(s) "
                f"({data['total_object_detections']} detection record(s)):"
            ]
            for s in data["sightings"]:
                lines.append(
                    f"- {s['label']} at **{s['location']}** ({s['timestamp']})"
                )
            return AgentResponse(
                answer="\n".join(lines),
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        # 5. Objects detected / When was X detected / General frame search
        obj_type = None
        for candidate in ("truck", "sedan", "car", "vehicle", "person", "people"):
            if re.search(rf"\b{candidate}\b", q_lower):
                obj_type = "person" if candidate == "people" else candidate
                break

        if "what objects" in q_lower or "objects were detected" in q_lower or "in the video" in q_lower:
            tools_used.append("search_frames")
            data = json.loads(tool_map["search_frames"].invoke({"session_id": session_id}))
            if not data["found"]:
                return AgentResponse(
                    answer="No detected objects or analyzed frames were found in the database.",
                    tools_used=tools_used,
                    provider_used="langchain_tool_router",
                )
            lines = [f"**Objects & Activities Detected Across {data['count']} Frame(s):**"]
            for fr in data["frames"]:
                obj_labels = ", ".join(o["description"] for o in fr["objects"]) or "None"
                lines.append(
                    f"- `{fr['frame_id']}` ({fr['timestamp']}, **{fr['location']}**): **{obj_labels}** — {fr['description']}"
                )
            return AgentResponse(
                answer="\n".join(lines),
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        # General frame + event search
        tools_used.append("search_frames")
        search_args: Dict[str, Any] = {
            "object_type": obj_type,
            "color": color,
            "location": location,
            "session_id": session_id,
        }
        if not obj_type and not color and not location:
            # Extract meaningful keywords for FTS5 query
            stop = {"what", "when", "where", "show", "find", "all", "the", "was", "were", "near", "did", "any", "are", "there"}
            kw_tokens = [w for w in re.findall(r"[a-zA-Z0-9]+", q_lower) if w not in stop and len(w) > 2]
            if kw_tokens:
                search_args["query"] = " ".join(kw_tokens[:4])

        data = json.loads(tool_map["search_frames"].invoke(search_args))
        if not data["found"]:
            return AgentResponse(
                answer="The requested information was not found in the database.",
                tools_used=tools_used,
                provider_used="langchain_tool_router",
            )

        lines = [f"**Matching Database Records ({data['count']} frame(s)):**"]
        for fr in data["frames"]:
            obj_text = ", ".join(o["description"] for o in fr["objects"]) or "No labeled objects"
            lines.append(
                f"- `{fr['frame_id']}` at **{fr['location']}** ({fr['timestamp']}): {fr['description']} [Objects: {obj_text}]"
            )
        return AgentResponse(
            answer="\n".join(lines),
            tools_used=tools_used,
            provider_used="langchain_tool_router",
        )
