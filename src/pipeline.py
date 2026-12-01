"""End-to-end monitoring pipelines unifying Demo Mode and Real Video Vision Mode."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from config.settings import Settings, get_settings
from src.agent.analyst import SecurityAnalystAgent
from src.alerts.engine import SecurityAlertEngine
from src.context.manager import ContextManager
from src.database.repository import SecurityRepository
from src.database.session import DatabaseManager, get_db_manager
from src.detection.engine import EventDetectionEngine
from src.indexing.service import FrameIndexingService
from src.simulator.generator import DroneDataSimulator, SimulatedPatrolItem
from src.summarization.summarizer import SessionSummarizer
from src.telemetry.processor import TelemetryProcessor
from src.video.processor import VideoFrameProcessor
from src.vision.analyzer import SimulatedDemoAnalyzer, VLMFrameAnalyzer


@dataclass
class PipelineResult:
    """Summary of a completed simulated or real-video ingestion pipeline run."""

    session_id: str
    mode: str
    frames_processed: int
    events_created: int
    alerts_triggered: int
    summary: str


class SecurityPipelineService:
    """High-level facade wiring all 11 backend modules together."""

    def __init__(
        self,
        db_manager: Optional[DatabaseManager] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.db_manager = db_manager or get_db_manager()
        self.repository = SecurityRepository(self.db_manager)
        self.indexer = FrameIndexingService(self.db_manager)
        self.telemetry_processor = TelemetryProcessor(self.repository, self.settings)
        self.detection_engine = EventDetectionEngine(self.repository, self.settings)
        self.alert_engine = SecurityAlertEngine(self.repository)
        self.summarizer = SessionSummarizer(self.repository)
        self.context_manager = ContextManager(self.repository, self.indexer, self.settings)
        self.agent = SecurityAnalystAgent(
            repository=self.repository,
            indexer=self.indexer,
            context_manager=self.context_manager,
            summarizer=self.summarizer,
            settings=self.settings,
        )
        self.simulator = DroneDataSimulator()
        self.demo_analyzer = SimulatedDemoAnalyzer()
        self.vlm_analyzer = VLMFrameAnalyzer(self.settings)
        self.video_processor = VideoFrameProcessor(self.settings)

    def run_simulated_session(
        self,
        scenario_name: str = "Standard 24-Hour Property Patrol",
        session_name: Optional[str] = None,
        custom_items: Optional[List[SimulatedPatrolItem]] = None,
    ) -> PipelineResult:
        """Execute a complete simulated Demo Mode monitoring session."""
        items = custom_items or self.simulator.generate_scenario(scenario_name)
        session = self.repository.create_session(
            name=session_name or f"Simulated: {scenario_name}",
            mode="simulated_demo",
            source_name=scenario_name,
        )

        total_events = 0
        total_alerts = 0

        for item in items:
            tel_record, tel_ctx = self.telemetry_processor.process_and_store(
                item.to_telemetry_schema(session.session_id)
            )
            analysis = self.demo_analyzer.analyze_simulated_frame(
                frame_id=item.frame_id,
                timestamp=item.timestamp,
                location=item.location,
                description=item.description,
            )
            frame_rec = self.repository.save_frame_analysis(
                session_id=session.session_id,
                analysis=analysis,
                telemetry_id=tel_record.id,
                image_path=None,
            )
            candidates = self.detection_engine.evaluate_frame(
                session_id=session.session_id,
                analysis=analysis,
                telemetry_ctx=tel_ctx,
            )
            events, alerts = self.alert_engine.record_candidates(
                session_id=session.session_id,
                frame_db_id=frame_rec.id,
                frame_id=analysis.frame_id,
                timestamp=analysis.timestamp,
                candidates=candidates,
            )
            self.indexer.index_frame(frame_rec.id)
            total_events += len(events)
            total_alerts += len(alerts)

        summary = self.summarizer.generate_one_sentence_summary(
            session_id=session.session_id,
            persist=True,
        )
        self.repository.complete_session(session.session_id, summary=summary)

        return PipelineResult(
            session_id=session.session_id,
            mode="simulated_demo",
            frames_processed=len(items),
            events_created=total_events,
            alerts_triggered=total_alerts,
            summary=summary,
        )

    def run_video_vision_session(
        self,
        video_path: str | Path,
        monitored_location: str = "Main Gate",
        camera_position: str = "Drone-Gimbal-Front",
        sample_interval_sec: Optional[float] = None,
        max_frames: Optional[int] = None,
        session_name: Optional[str] = None,
        start_time: Optional[datetime] = None,
        vlm_provider_override: Optional[str] = None,
    ) -> PipelineResult:
        """Extract frames from an uploaded video via OpenCV, analyze with VLM, detect events, and index."""
        path = Path(video_path)
        session = self.repository.create_session(
            name=session_name or f"Video Analysis: {path.name}",
            mode="real_video_vlm",
            source_name=path.name,
        )

        extracted_frames = self.video_processor.extract_frames(
            video_path=path,
            session_id=session.session_id,
            sample_interval_sec=sample_interval_sec,
            max_frames=max_frames,
            start_time=start_time,
        )
        telemetry_payloads = self.simulator.generate_telemetry_for_video_frames(
            session_id=session.session_id,
            frame_ids_and_timestamps=[(f.frame_id, f.timestamp) for f in extracted_frames],
            monitored_location=monitored_location,
            camera_position=camera_position,
        )

        total_events = 0
        total_alerts = 0

        for ext_frame, tel_schema in zip(extracted_frames, telemetry_payloads):
            tel_record, tel_ctx = self.telemetry_processor.process_and_store(tel_schema)
            analysis = self.vlm_analyzer.analyze_image_frame(
                frame_id=ext_frame.frame_id,
                timestamp=ext_frame.timestamp,
                location=monitored_location,
                image_path=ext_frame.image_path,
                provider_override=vlm_provider_override,
            )
            frame_rec = self.repository.save_frame_analysis(
                session_id=session.session_id,
                analysis=analysis,
                telemetry_id=tel_record.id,
                image_path=ext_frame.image_path,
            )
            candidates = self.detection_engine.evaluate_frame(
                session_id=session.session_id,
                analysis=analysis,
                telemetry_ctx=tel_ctx,
            )
            events, alerts = self.alert_engine.record_candidates(
                session_id=session.session_id,
                frame_db_id=frame_rec.id,
                frame_id=analysis.frame_id,
                timestamp=analysis.timestamp,
                candidates=candidates,
            )
            self.indexer.index_frame(frame_rec.id)
            total_events += len(events)
            total_alerts += len(alerts)

        summary = self.summarizer.generate_one_sentence_summary(
            session_id=session.session_id,
            persist=True,
        )
        self.repository.complete_session(session.session_id, summary=summary)

        return PipelineResult(
            session_id=session.session_id,
            mode="real_video_vlm",
            frames_processed=len(extracted_frames),
            events_created=total_events,
            alerts_triggered=total_alerts,
            summary=summary,
        )
