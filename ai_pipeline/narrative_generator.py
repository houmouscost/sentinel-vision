"""Natural-language narrative generation.

Takes structured pipeline results (detections, tracks, zone events,
activities) and produces concise, human-readable narrative strings.
Examples:

    "Person #5 entered the restricted zone at 14:32 while a vehicle was
    parked nearby."

    "Three people gathered near the south entrance; one began loitering
    for over a minute."

Two engines are provided:

* :class:`TemplateNarrativeEngine` - deterministic, rule/template based
  (always available, no external services).
* :class:`LLMNarrativeEngine` - calls out to an external LLM via a pluggable
  client interface. Disabled by default.

:func:`build_narrative_generator` picks the right engine from config.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .activity_recognizer import Activity, ActivityType
from .tracker import Track
from .zone_detector import ZoneEvent, ZoneEventType, ZoneType

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------
@dataclass
class NarrativeContext:
    """Extra context attached to a narrative generation call."""

    camera_id: str = ""
    camera_name: str = ""
    timestamp: float = 0.0
    location: str = ""
    scene_summary: str = ""
    nearby_objects: List[str] = field(default_factory=list)
    extras: Dict[str, Any] = field(default_factory=dict)

    @property
    def clock_time(self) -> str:
        if not self.timestamp:
            return ""
        try:
            return datetime.fromtimestamp(self.timestamp).strftime("%H:%M")
        except Exception:  # pragma: no cover
            return ""

    @property
    def datetime_obj(self) -> Optional[datetime]:
        if not self.timestamp:
            return None
        try:
            return datetime.fromtimestamp(self.timestamp)
        except Exception:  # pragma: no cover
            return None


# ---------------------------------------------------------------------------
# Engine interface
# ---------------------------------------------------------------------------
class BaseNarrativeEngine(ABC):
    """Abstract narrative generator."""

    @abstractmethod
    def generate(self, events: List[Any], context: Optional[NarrativeContext] = None) -> str:
        ...


# ---------------------------------------------------------------------------
# Template engine
# ---------------------------------------------------------------------------
class TemplateNarrativeEngine(BaseNarrativeEngine):
    """Deterministic, template-based narrative engine."""

    # Map activity type -> human description templates.
    ACTIVITY_TEMPLATES: Dict[ActivityType, str] = {
        ActivityType.WALKING: "Track #{ids} is walking.",
        ActivityType.RUNNING: "Track #{ids} is running.",
        ActivityType.STANDING: "Track #{ids} is standing still.",
        ActivityType.LOITERING: "Track #{ids} has been loitering.",
        ActivityType.GATHERING: "A group of {n} people gathered (tracks {ids}).",
        ActivityType.FIGHTING: "Tracks #{ids} appear to be fighting.",
        ActivityType.FALLING: "Track #{ids} appears to have fallen.",
    }

    def generate(self, events: List[Any], context: Optional[NarrativeContext] = None) -> str:
        context = context or NarrativeContext()
        parts: List[str] = []

        zone_events = [e for e in events if isinstance(e, ZoneEvent)]
        activities = [e for e in events if isinstance(e, Activity)]
        other = [
            e for e in events
            if not isinstance(e, (ZoneEvent, Activity))
        ]

        # 1. Zone events get priority framing.
        for ev in zone_events:
            parts.append(self._render_zone_event(ev, context))

        # 2. Activities.
        for act in activities:
            parts.append(self._render_activity(act, context))

        # 3. Surrounding context: nearby vehicles, etc.
        context_phrase = self._context_phrase(context, zone_events, activities)
        if context_phrase:
            parts.append(context_phrase)

        if other:
            parts.append(self._render_other(other, context))

        if not parts:
            return ""

        narrative = " ".join(p for p in parts if p)
        # Compose final sentence with the timestamp prefix when present.
        return self._with_timestamp(narrative, context)

    # ------------------------------------------------------------------ #
    def _render_zone_event(self, ev: ZoneEvent, ctx: NarrativeContext) -> str:
        who = self._subject(ev.class_name, ev.track_id)
        zone_phrase = self._zone_phrase(ev)

        if ev.event_type == ZoneEventType.ENTRY:
            verb = "entered"
            tail = f" at {self._clock(ev.timestamp, ctx)}" if not ctx.clock_time else ""
            return f"{who} {verb} {zone_phrase}{tail}."
        if ev.event_type == ZoneEventType.EXIT:
            verb = "left"
            return f"{who} {verb} {zone_phrase}."
        if ev.event_type == ZoneEventType.LOITER:
            mins = int(ev.dwell_seconds // 60)
            secs = int(ev.dwell_seconds % 60)
            duration = f"{mins}m{secs:02d}s" if mins else f"{secs}s"
            return f"{who} has been loitering in {zone_phrase} for {duration}."
        if ev.event_type == ZoneEventType.PRESENT:
            return f"{who} is present in {zone_phrase}."
        return ""

    # ------------------------------------------------------------------ #
    def _render_activity(self, act: Activity, ctx: NarrativeContext) -> str:
        ids = ", ".join(str(i) for i in act.track_ids)
        template = self.ACTIVITY_TEMPLATES.get(act.activity_type)
        if not template:
            return act.description or ""
        text = template.format(ids=ids, n=len(act.track_ids))
        if act.description:
            text += f" ({act.description})"
        return text

    # ------------------------------------------------------------------ #
    def _context_phrase(
        self,
        ctx: NarrativeContext,
        zone_events: List[ZoneEvent],
        activities: List[Activity],
    ) -> str:
        """Mention nearby stationary objects (e.g. parked vehicles)."""
        if not ctx.nearby_objects:
            return ""
        if not zone_events:
            return ""
        objs = ", ".join(ctx.nearby_objects[:3])
        return f"Nearby, {objs} {'was' if len(ctx.nearby_objects) == 1 else 'were'} observed."

    # ------------------------------------------------------------------ #
    def _render_other(self, other: List[Any], ctx: NarrativeContext) -> str:
        try:
            return " ".join(str(o) for o in other)
        except Exception:  # pragma: no cover
            return ""

    # ------------------------------------------------------------------ #
    @staticmethod
    def _subject(class_name: str, track_id: int) -> str:
        name = (class_name or "subject").lower()
        if name == "person":
            return f"Person #{track_id}"
        return f"{name.capitalize()} #{track_id}"

    @staticmethod
    def _zone_phrase(ev: ZoneEvent) -> str:
        article = "the" if ev.zone_type == ZoneType.RESTRICTED else "a"
        return f"{article} {ev.zone_name.lower()}"

    @staticmethod
    def _clock(ts: float, ctx: NarrativeContext) -> str:
        try:
            return datetime.fromtimestamp(ts).strftime("%H:%M")
        except Exception:  # pragma: no cover
            return ""

    @staticmethod
    def _with_timestamp(text: str, ctx: NarrativeContext) -> str:
        if not ctx.clock_time:
            return text
        # Avoid double timestamps if the text already references time.
        if "at " in text and any(c.isdigit() for c in text.split("at ")[-1][:5]):
            return text
        return f"[{ctx.clock_time}] {text}"


# ---------------------------------------------------------------------------
# LLM engine (optional)
# ---------------------------------------------------------------------------
class LLMClient(ABC):
    """Minimal LLM client interface for pluggable providers."""

    @abstractmethod
    def complete(self, prompt: str, **kwargs: Any) -> str:
        ...


@dataclass
class CallableLLMClient(LLMClient):
    """Wrap a bare callable (e.g. ``openai.ChatCompletion`` shim)."""

    fn: Callable[[str], str]

    def complete(self, prompt: str, **kwargs: Any) -> str:
        return self.fn(prompt)


class LLMNarrativeEngine(BaseNarrativeEngine):
    """Narrative engine backed by an external LLM.

    Falls back to the template engine if the LLM call fails or no client
    is configured.
    """

    SYSTEM_PROMPT = (
        "You are an audit-grade surveillance narrative generator. Given "
        "structured events, produce ONE concise, factual, time-stamped "
        "sentence in plain English. Avoid speculation."
    )

    def __init__(
        self,
        client: Optional[LLMClient] = None,
        fallback: Optional[BaseNarrativeEngine] = None,
    ) -> None:
        self.client = client
        self.fallback = fallback or TemplateNarrativeEngine()

    def set_client(self, client: LLMClient) -> None:
        self.client = client

    def generate(self, events: List[Any], context: Optional[NarrativeContext] = None) -> str:
        context = context or NarrativeContext()
        if self.client is None:
            return self.fallback.generate(events, context)
        try:
            prompt = self._build_prompt(events, context)
            response = self.client.complete(prompt)
            response = response.strip()
            if response:
                return response
        except Exception:  # pragma: no cover
            logger.warning("LLM narrative generation failed; using template", exc_info=True)
        return self.fallback.generate(events, context)

    # ------------------------------------------------------------------ #
    def _build_prompt(self, events: List[Any], context: NarrativeContext) -> str:
        lines = [self.SYSTEM_PROMPT, ""]
        if context.camera_name:
            lines.append(f"Camera: {context.camera_name}")
        if context.clock_time:
            lines.append(f"Time: {context.clock_time}")
        if context.nearby_objects:
            lines.append("Nearby: " + ", ".join(context.nearby_objects))
        lines.append("Events:")
        for ev in events:
            lines.append(f"  - {self._serialise(ev)}")
        lines.append("")
        lines.append("Narrative:")
        return "\n".join(lines)

    @staticmethod
    def _serialise(ev: Any) -> str:
        if isinstance(ev, ZoneEvent):
            return (
                f"ZoneEvent(zone={ev.zone_name}/{ev.zone_type.value}, "
                f"action={ev.event_type.value}, track={ev.track_id}, "
                f"class={ev.class_name}, dwell={ev.dwell_seconds:.1f}s)"
            )
        if isinstance(ev, Activity):
            return (
                f"Activity(type={ev.activity_type.value}, tracks={ev.track_ids}, "
                f"confidence={ev.confidence:.2f})"
            )
        return str(ev)


# ---------------------------------------------------------------------------
# Public facade
# ---------------------------------------------------------------------------
class NarrativeGenerator:
    """Public facade. Defaults to the template engine; can use an LLM."""

    def __init__(
        self,
        engine: Optional[BaseNarrativeEngine] = None,
        use_llm: bool = False,
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        if engine is not None:
            self.engine: BaseNarrativeEngine = engine
        elif use_llm:
            self.engine = LLMNarrativeEngine(client=llm_client)
        else:
            self.engine = TemplateNarrativeEngine()

    def generate(self, events: List[Any], context: Optional[NarrativeContext] = None) -> str:
        return self.engine.generate(events, context)

    def attach_llm(self, client: LLMClient) -> None:
        """Swap in an LLM backend at runtime."""
        if isinstance(self.engine, LLMNarrativeEngine):
            self.engine.set_client(client)
        else:
            self.engine = LLMNarrativeEngine(client=client, fallback=self.engine)
