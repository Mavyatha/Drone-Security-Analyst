"""Vision Language Model (VLM) analyzer and clearly separated Demo-mode text parser."""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from config.settings import Settings, get_settings
from src.vision.schemas import DetectedObjectSchema, FrameAnalysisSchema

COLORS = (
    "blue",
    "red",
    "white",
    "black",
    "silver",
    "gray",
    "grey",
    "green",
    "yellow",
    "orange",
    "brown",
    "dark",
)

VEHICLE_KEYWORDS = (
    "ford f150",
    "f150",
    "pickup truck",
    "pickup",
    "truck",
    "van",
    "suv",
    "sedan",
    "car",
    "vehicle",
    "motorcycle",
)

PERSON_KEYWORDS = (
    "two people",
    "three people",
    "people",
    "person",
    "pedestrian",
    "man",
    "woman",
    "worker",
    "courier",
    "intruder",
)

ACTIVITY_PATTERNS = [
    ("entering", "Vehicle entering property"),
    ("loitering", "Person loitering"),
    ("standing", "Person standing stationary"),
    ("walking", "Walking across area"),
    ("parked", "Vehicle parked"),
    ("inspecting", "Area inspection"),
    ("near the main gate", "Activity near main gate"),
    ("near the gate", "Activity near main gate"),
    ("near the garage", "Activity near garage"),
    ("restricted zone", "Movement in restricted zone"),
]


class VLMConfigurationError(RuntimeError):
    """Raised when Vision Mode is invoked without valid VLM API credentials."""


class StructuredDescriptionParser:
    """Extracts structured objects and activities from text descriptions (used for Demo Mode and caption parsing)."""

    @staticmethod
    def parse(
        frame_id: str,
        timestamp: datetime,
        location: str,
        description: str,
        analysis_mode: str = "simulated_demo",
        is_simulated: bool = True,
    ) -> FrameAnalysisSchema:
        lower = description.lower()
        objects: List[DetectedObjectSchema] = []

        detected_color: Optional[str] = None
        for c in COLORS:
            if re.search(rf"\b{re.escape(c)}\b", lower):
                detected_color = "gray" if c == "grey" else c
                break

        # Detect vehicles
        matched_vehicle: Optional[str] = None
        for kw in VEHICLE_KEYWORDS:
            if kw in lower:
                matched_vehicle = kw
                break

        if matched_vehicle:
            is_truck = any(t in lower for t in ("truck", "f150", "pickup"))
            obj_type = "truck" if is_truck else "vehicle"
            if "ford f150" in lower:
                label_core = "Ford F150 pickup truck"
            elif "pickup" in lower:
                label_core = "pickup truck"
            elif "truck" in lower:
                label_core = "truck"
            elif "sedan" in lower:
                label_core = "sedan"
            elif "suv" in lower:
                label_core = "SUV"
            elif "van" in lower:
                label_core = "van"
            else:
                label_core = matched_vehicle
            full_desc = (
                f"{detected_color.capitalize()} {label_core}"
                if detected_color
                else label_core.capitalize()
            )
            attrs: Dict[str, Any] = {"category": "vehicle"}
            if detected_color:
                attrs["color"] = detected_color
            if "f150" in lower:
                attrs["make_model"] = "Ford F150"
            objects.append(
                DetectedObjectSchema(
                    type=obj_type,
                    description=full_desc,
                    attributes=attrs,
                )
            )

        # Detect people
        matched_person: Optional[str] = None
        for kw in PERSON_KEYWORDS:
            if re.search(rf"\b{re.escape(kw)}\b", lower):
                matched_person = kw
                break

        if matched_person:
            count = 1
            if "two people" in lower:
                count = 2
            elif "three people" in lower:
                count = 3
            person_desc = f"{count} people" if count > 1 else "Person"
            attrs = {"count": count}
            if detected_color and not matched_vehicle:
                attrs["clothing_color"] = detected_color
            objects.append(
                DetectedObjectSchema(
                    type="person",
                    description=person_desc,
                    attributes=attrs,
                )
            )

        # Extract activities
        activities: List[str] = []
        for pattern, label in ACTIVITY_PATTERNS:
            if pattern in lower and label not in activities:
                activities.append(label)
        if not activities:
            activities.append(f"Observed scene at {location}")

        security_notes: List[str] = []
        if "restricted" in lower or "restricted" in location.lower():
            security_notes.append("Activity inside or adjacent to restricted zone")
        if "loitering" in lower or "midnight" in lower:
            security_notes.append("Potential loitering or late-night presence")

        return FrameAnalysisSchema(
            frame_id=frame_id,
            timestamp=timestamp,
            objects=objects,
            activities=activities,
            location=location,
            description=description,
            analysis_mode=analysis_mode,  # type: ignore[arg-type]
            is_simulated=is_simulated,
            potential_security_notes=security_notes,
        )


class SimulatedDemoAnalyzer:
    """Explicit Demo Mode analyzer for simulated text frame descriptions (never claims VLM image inspection)."""

    def analyze_simulated_frame(
        self,
        frame_id: str,
        timestamp: datetime,
        location: str,
        description: str,
    ) -> FrameAnalysisSchema:
        if not description or not description.strip():
            raise ValueError("Simulated frame description cannot be empty.")
        return StructuredDescriptionParser.parse(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            description=description.strip(),
            analysis_mode="simulated_demo",
            is_simulated=True,
        )


class VLMFrameAnalyzer:
    """Real Vision Language Model analyzer for uploaded video frames (OpenAI, Gemini, Hugging Face)."""

    SYSTEM_PROMPT = (
        "You are a drone aerial security vision analyzer. Inspect the image frame and return ONLY valid JSON "
        "matching this exact schema:\n"
        "{\n"
        '  "description": "Concise 1-sentence factual description of what is visible in the frame",\n'
        '  "objects": [\n'
        '    {"type": "person|truck|car|vehicle|bicycle|animal|package|other", '
        '"description": "e.g., Blue pickup truck", "attributes": {"color": "blue"}}\n'
        "  ],\n"
        '  "activities": ["List of visible activities"],\n'
        '  "potential_security_notes": ["Any potential security observations or empty list"]\n'
        "}\n"
        "Do not invent objects not visible in the frame. Return pure JSON without markdown fences."
    )

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @staticmethod
    def _extract_json_block(raw_text: str) -> Dict[str, Any]:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise ValueError(f"VLM response did not contain valid JSON: {raw_text[:200]}")
        return json.loads(match.group(0))

    def analyze_image_frame(
        self,
        frame_id: str,
        timestamp: datetime,
        location: str,
        image_path: str | Path,
        provider_override: Optional[str] = None,
    ) -> FrameAnalysisSchema:
        path = Path(image_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Frame image not found: {path}")

        provider = (provider_override or self.settings.resolved_vlm_provider()).lower()
        if provider == "unconfigured":
            raise VLMConfigurationError(
                "No Vision Language Model API key is configured. Set OPENAI_API_KEY, "
                "GOOGLE_API_KEY, or HUGGINGFACEHUB_API_TOKEN in your environment or .env file, "
                "or use Demo Mode for simulated frame analysis."
            )

        if provider == "mock":
            # Deterministic mock used strictly in automated tests when explicitly requested.
            return StructuredDescriptionParser.parse(
                frame_id=frame_id,
                timestamp=timestamp,
                location=location,
                description=f"Mock vision analysis for {path.name} at {location}.",
                analysis_mode="vision_mock",
                is_simulated=False,
            )

        if provider == "openai":
            return self._analyze_with_openai(frame_id, timestamp, location, path)
        if provider == "gemini":
            return self._analyze_with_gemini(frame_id, timestamp, location, path)
        if provider == "huggingface":
            return self._analyze_with_huggingface(frame_id, timestamp, location, path)

        raise VLMConfigurationError(f"Unsupported VLM provider '{provider}'.")

    def _analyze_with_openai(
        self,
        frame_id: str,
        timestamp: datetime,
        location: str,
        image_path: Path,
    ) -> FrameAnalysisSchema:
        if not self.settings.openai_api_key.strip():
            raise VLMConfigurationError("OPENAI_API_KEY is missing.")

        from openai import OpenAI

        image_b64 = base64.b64encode(image_path.read_bytes()).decode("utf-8")
        client = OpenAI(api_key=self.settings.openai_api_key)
        response = client.chat.completions.create(
            model=self.settings.openai_vision_model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Location context: {location}. Timestamp: {timestamp.isoformat()}. Analyze this drone frame.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                        },
                    ],
                },
            ],
        )
        raw_content = response.choices[0].message.content or "{}"
        parsed = self._extract_json_block(raw_content)
        return self._build_validated_schema(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            parsed=parsed,
            analysis_mode="vision_openai",
        )

    def _analyze_with_gemini(
        self,
        frame_id: str,
        timestamp: datetime,
        location: str,
        image_path: Path,
    ) -> FrameAnalysisSchema:
        if not self.settings.google_api_key.strip():
            raise VLMConfigurationError("GOOGLE_API_KEY is missing.")

        from google import genai
        from PIL import Image

        client = genai.Client(api_key=self.settings.google_api_key)
        with Image.open(image_path) as img:
            prompt = (
                f"{self.SYSTEM_PROMPT}\n"
                f"Location context: {location}. Timestamp: {timestamp.isoformat()}."
            )
            response = client.models.generate_content(
                model=self.settings.gemini_vision_model,
                contents=[prompt, img],
            )

        raw_content = getattr(response, "text", "") or "{}"
        parsed = self._extract_json_block(raw_content)
        return self._build_validated_schema(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            parsed=parsed,
            analysis_mode="vision_gemini",
        )

    def _analyze_with_huggingface(
        self,
        frame_id: str,
        timestamp: datetime,
        location: str,
        image_path: Path,
    ) -> FrameAnalysisSchema:
        if not self.settings.huggingfacehub_api_token.strip():
            raise VLMConfigurationError("HUGGINGFACEHUB_API_TOKEN is missing.")

        api_url = f"https://api-inference.huggingface.co/models/{self.settings.hf_vision_model}"
        headers = {"Authorization": f"Bearer {self.settings.huggingfacehub_api_token}"}
        resp = requests.post(
            api_url,
            headers=headers,
            data=image_path.read_bytes(),
            timeout=45,
        )
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, list) and payload and "generated_text" in payload[0]:
            caption = str(payload[0]["generated_text"]).strip()
        else:
            caption = f"Vision caption unavailable; raw payload: {str(payload)[:150]}"

        return StructuredDescriptionParser.parse(
            frame_id=frame_id,
            timestamp=timestamp,
            location=location,
            description=caption,
            analysis_mode="vision_huggingface",
            is_simulated=False,
        )

    @staticmethod
    def _build_validated_schema(
        frame_id: str,
        timestamp: datetime,
        location: str,
        parsed: Dict[str, Any],
        analysis_mode: str,
    ) -> FrameAnalysisSchema:
        objects = [
            DetectedObjectSchema.model_validate(obj)
            for obj in parsed.get("objects", [])
            if isinstance(obj, dict)
        ]
        description = str(parsed.get("description") or f"Frame captured at {location}").strip()
        activities = [str(a) for a in parsed.get("activities", []) if str(a).strip()]
        notes = [str(n) for n in parsed.get("potential_security_notes", []) if str(n).strip()]

        return FrameAnalysisSchema(
            frame_id=frame_id,
            timestamp=timestamp,
            objects=objects,
            activities=activities or [f"Observed scene at {location}"],
            location=location,
            description=description,
            analysis_mode=analysis_mode,  # type: ignore[arg-type]
            is_simulated=False,
            potential_security_notes=notes,
        )
