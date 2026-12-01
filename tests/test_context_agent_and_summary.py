"""Tests for bounded ContextManager, LangChain analyst agent tools, grounding, and summarization."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage


def test_context_manager_respects_bounds(pipeline, test_settings):
    test_settings.max_context_events = 3
    test_settings.max_context_frames = 2
    test_settings.max_context_alerts = 2

    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    ctx = pipeline.context_manager.build_context(session_id=res.session_id, query="Ford F150")

    assert len(ctx.recent_events) <= 3
    assert len(ctx.relevant_frames) <= 2
    assert len(ctx.active_alerts) <= 2
    assert ctx.total_frames_in_scope == 8
    prompt_text = ctx.to_prompt_text()
    assert "Repeated/Frequent Object Sightings" in prompt_text


def test_agent_grounded_responses_and_no_hallucination(pipeline):
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    sid = res.session_id

    # Blue truck count
    r1 = pipeline.agent.ask("How many times did the blue truck appear?", session_id=sid)
    assert "3" in r1.answer
    assert "count_object_sightings" in r1.tools_used

    # Objects detected
    r2 = pipeline.agent.ask("What objects were detected today?", session_id=sid)
    assert "Ford F150" in r2.answer
    assert "search_frames" in r2.tools_used

    # Alerts requiring attention
    r3 = pipeline.agent.ask("Which alerts require attention?", session_id=sid)
    assert "ALT-" in r3.answer
    assert "search_alerts" in r3.tools_used

    # Negative case: non-existent entity must NOT be hallucinated
    r4 = pipeline.agent.ask("How many times did a purple helicopter appear?", session_id=sid)
    assert "not found" in r4.answer.lower()


def test_mocked_langchain_llm_tool_calling_loop(pipeline, test_settings):
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    test_settings.openai_api_key = "sk-test-mock-key"

    first_ai = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "count_object_sightings",
                "args": {"object_query": "truck", "color": "blue", "session_id": res.session_id},
                "id": "call_001",
            }
        ],
    )
    second_ai = AIMessage(
        content="Based on database records, the blue truck appeared in 3 frames at Main Gate and Garage."
    )

    fake_llm = MagicMock()
    fake_llm_with_tools = MagicMock()
    fake_llm_with_tools.invoke.side_effect = [first_ai, second_ai]
    fake_llm.bind_tools.return_value = fake_llm_with_tools

    with patch("langchain_openai.ChatOpenAI", return_value=fake_llm):
        reply = pipeline.agent.ask(
            "How many times did the blue truck appear?",
            session_id=res.session_id,
            provider_override="openai",
        )

    assert reply.provider_used == "langchain_openai"
    assert reply.tools_used == ["count_object_sightings"]
    assert "3 frames" in reply.answer


def test_session_summarizer_real_and_empty(pipeline):
    # Empty session
    empty_sess = pipeline.repository.create_session(name="Empty Session")
    empty_sum = pipeline.summarizer.generate_one_sentence_summary(session_id=empty_sess.session_id)
    assert "No frames" in empty_sum

    # Populated simulated session
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    assert "8 frames analyzed" in res.summary
    assert "4 vehicle sightings" in res.summary
    assert "4 person sightings" in res.summary
    assert "security alert" in res.summary
