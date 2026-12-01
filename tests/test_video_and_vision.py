"""Unit & integration tests for OpenCV video processing, VLM analysis, and Demo Mode resilience."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from src.video.processor import VideoFrameProcessor, VideoProcessingError
from src.vision.analyzer import (
    SimulatedDemoAnalyzer,
    VLMConfigurationError,
    VLMFrameAnalyzer,
)
from src.vision.schemas import FrameAnalysisSchema


def _create_dummy_video(path: Path, num_frames: int = 30, fps: float = 10.0) -> Path:
    """Create a synthetic AVI/MP4 video file using OpenCV for deterministic testing."""
    fourcc = cv2.VideoWriter_fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened(), "OpenCV VideoWriter failed to open test file."
    for idx in range(num_frames):
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        frame[:, :, 0] = (idx * 8) % 255  # blue gradient
        cv2.putText(frame, f"F{idx}", (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        writer.write(frame)
    writer.release()
    return path


def test_video_frame_extraction(tmp_path: Path, test_settings):
    video_path = _create_dummy_video(tmp_path / "patrol.avi", num_frames=30, fps=10.0)
    processor = VideoFrameProcessor(test_settings)
    frames = processor.extract_frames(
        video_path=video_path,
        session_id="sess_vid_1",
        sample_interval_sec=1.0,
        max_frames=5,
        start_time=datetime(2026, 12, 1, 12, 0, 0),
    )
    assert len(frames) == 3  # 3 seconds of video sampled every 1.0s
    assert frames[0].frame_id == "frame_001"
    assert Path(frames[0].image_path).exists()
    assert frames[1].offset_seconds == 1.0


def test_invalid_video_rejected(tmp_path: Path, test_settings):
    processor = VideoFrameProcessor(test_settings)
    with pytest.raises(VideoProcessingError):
        processor.extract_frames(tmp_path / "does_not_exist.mp4", session_id="s1")

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("not a video", encoding="utf-8")
    with pytest.raises(VideoProcessingError):
        processor.extract_frames(bad_ext, session_id="s1")

    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"corrupted binary bytes")
    with pytest.raises(VideoProcessingError):
        processor.extract_frames(corrupt, session_id="s1")


def test_missing_vlm_credentials_do_not_crash_demo_mode(tmp_path: Path, pipeline):
    # Vision mode raises clear configuration error when no keys are set
    img_path = tmp_path / "frame.jpg"
    cv2.imwrite(str(img_path), np.zeros((100, 100, 3), dtype=np.uint8))

    with pytest.raises(VLMConfigurationError):
        pipeline.vlm_analyzer.analyze_image_frame(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 12, 0, 0),
            location="Main Gate",
            image_path=img_path,
        )

    # Demo mode must still succeed seamlessly without any API keys
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    assert res.frames_processed == 8
    assert res.events_created >= 8
    assert res.alerts_triggered >= 3


def test_simulated_analyzer_rejects_empty_description():
    analyzer = SimulatedDemoAnalyzer()
    with pytest.raises(ValueError):
        analyzer.analyze_simulated_frame(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 12, 0, 0),
            location="Main Gate",
            description="   ",
        )


def test_structured_schema_validation_rejects_invalid_mode():
    with pytest.raises(ValidationError):
        FrameAnalysisSchema(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 12, 0, 0),
            location="Main Gate",
            description="Test frame",
            analysis_mode="invalid_mode",  # type: ignore[arg-type]
        )


def test_mocked_openai_vlm_pipeline(tmp_path: Path, test_settings, pipeline):
    video_path = _create_dummy_video(tmp_path / "gate.avi", num_frames=20, fps=10.0)
    test_settings.openai_api_key = "sk-test-mock-key"

    fake_json = (
        '{"description": "Blue pickup truck arriving at main gate.", '
        '"objects": [{"type": "truck", "description": "Blue pickup truck", "attributes": {"color": "blue"}}], '
        '"activities": ["Vehicle near main gate"], '
        '"potential_security_notes": []}'
    )
    fake_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=fake_json))]
    )

    with patch("openai.OpenAI") as mock_openai:
        mock_openai.return_value.chat.completions.create.return_value = fake_resp
        res = pipeline.run_video_vision_session(
            video_path=video_path,
            monitored_location="Main Gate",
            sample_interval_sec=1.0,
            max_frames=2,
            vlm_provider_override="openai",
        )

    assert res.mode == "real_video_vlm"
    assert res.frames_processed == 2
    frames = pipeline.repository.list_frames(session_id=res.session_id)
    assert all(not f.is_simulated for f in frames)
    assert all(f.analysis_mode == "vision_openai" for f in frames)
    # Two sightings of the blue pickup truck in the video should trigger REPEATED_VEHICLE_SIGHTING!
    alerts = pipeline.repository.search_alerts(session_id=res.session_id)
    assert any(a.event_type == "REPEATED_VEHICLE_SIGHTING" for a in alerts)
