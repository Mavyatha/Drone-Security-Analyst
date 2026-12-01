"""OpenCV-based video reader, configurable frame sampler, and thumbnail writer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import cv2

from config.settings import Settings, get_settings


class VideoProcessingError(ValueError):
    """Raised when an uploaded video file is missing, unreadable, or invalid."""


@dataclass
class ExtractedFrame:
    """Metadata and saved image path for a sampled video frame."""

    frame_id: str
    frame_index: int
    offset_seconds: float
    timestamp: datetime
    image_path: str
    width: int
    height: int


class VideoFrameProcessor:
    """Extracts sampled frames from uploaded videos (MP4, AVI, MOV, MKV) via OpenCV."""

    SUPPORTED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv"}

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def extract_frames(
        self,
        video_path: str | Path,
        session_id: str,
        sample_interval_sec: Optional[float] = None,
        max_frames: Optional[int] = None,
        start_time: Optional[datetime] = None,
    ) -> List[ExtractedFrame]:
        """Sample frames at a configurable interval, save thumbnails, and return metadata."""
        path = Path(video_path)
        if not path.exists() or not path.is_file():
            raise VideoProcessingError(f"Video file does not exist: {path}")

        if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            raise VideoProcessingError(
                f"Unsupported video format '{path.suffix}'. Supported: {sorted(self.SUPPORTED_EXTENSIONS)}"
            )

        interval = float(sample_interval_sec or self.settings.frame_sample_interval_sec)
        if interval <= 0:
            raise VideoProcessingError("Sampling interval must be greater than 0 seconds.")

        limit = int(max_frames or self.settings.max_frames_per_video)
        if limit <= 0:
            raise VideoProcessingError("max_frames must be greater than 0.")

        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            raise VideoProcessingError(f"OpenCV could not open video file: {path.name}")

        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if fps <= 0.0 or fps > 240.0:
                fps = 30.0  # Safe fallback for streams lacking FPS metadata

            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            frame_step = max(1, int(round(fps * interval)))

            session_thumb_dir = self.settings.thumbnail_dir / session_id
            session_thumb_dir.mkdir(parents=True, exist_ok=True)
            base_ts = start_time or datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

            extracted: List[ExtractedFrame] = []
            current_idx = 0
            saved_count = 0

            while saved_count < limit:
                if total_frames > 0 and current_idx >= total_frames:
                    break

                cap.set(cv2.CAP_PROP_POS_FRAMES, current_idx)
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None or frame_bgr.size == 0:
                    break

                saved_count += 1
                frame_id = f"frame_{saved_count:03d}"
                offset_sec = round(current_idx / fps, 2)
                ts = base_ts + timedelta(seconds=offset_sec)

                # Resize large frames to sensible thumbnail dimensions while preserving aspect ratio
                h, w = frame_bgr.shape[:2]
                max_dim = 960
                if max(h, w) > max_dim:
                    scale = max_dim / float(max(h, w))
                    frame_to_save = cv2.resize(
                        frame_bgr,
                        (int(w * scale), int(h * scale)),
                        interpolation=cv2.INTER_AREA,
                    )
                else:
                    frame_to_save = frame_bgr

                thumb_path = session_thumb_dir / f"{frame_id}.jpg"
                written = cv2.imwrite(str(thumb_path), frame_to_save)
                if not written:
                    raise VideoProcessingError(f"Failed to write frame thumbnail: {thumb_path}")

                out_h, out_w = frame_to_save.shape[:2]
                extracted.append(
                    ExtractedFrame(
                        frame_id=frame_id,
                        frame_index=current_idx,
                        offset_seconds=offset_sec,
                        timestamp=ts,
                        image_path=str(thumb_path),
                        width=out_w,
                        height=out_h,
                    )
                )
                current_idx += frame_step

            if not extracted:
                raise VideoProcessingError(
                    f"No valid frames could be decoded from '{path.name}'."
                )

            return extracted
        finally:
            cap.release()
