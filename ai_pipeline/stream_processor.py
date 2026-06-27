"""RTSP stream ingestion + processing.

:class:`StreamProcessor` connects to an RTSP (or any OpenCV-readable) video
source, samples frames at a configurable FPS, runs them through the
:class:`SurveillancePipeline`, and emits results via a callback. It runs in
its own thread, handles reconnection, and supports clean shutdown.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .config import DEFAULT_CONFIG, PipelineConfig, StreamConfig
from .pipeline import PipelineResult, SurveillancePipeline
from .zone_detector import Zone

logger = logging.getLogger(__name__)


# Result callback signature: (result, frame) -> None
ResultCallback = Callable[[PipelineResult, Any], None]


@dataclass
class StreamStats:
    """Runtime statistics for a stream processor."""

    frames_captured: int = 0
    frames_processed: int = 0
    frames_dropped: int = 0
    reconnects: int = 0
    errors: int = 0
    last_fps: float = 0.0
    started_at: float = 0.0
    last_frame_at: float = 0.0


class StreamProcessor:
    """Connect to a video stream and run the pipeline on each frame.

    Parameters
    ----------
    stream_url:
        RTSP/HTTP/file URL or device index passed to ``cv2.VideoCapture``.
    camera_id:
        Logical camera identifier used by the pipeline.
    pipeline:
        A :class:`SurveillancePipeline` instance. If omitted, the process
        singleton is used.
    on_result:
        Callback invoked with ``(result, frame)`` for every processed
        frame. May be ``None`` if results are only consumed via
        :meth:`drain`.
    zones:
        Optional list of :class:`Zone` polygons for this camera.
    config:
        Optional :class:`StreamConfig`. Defaults to the pipeline's.
    """

    def __init__(
        self,
        stream_url: str,
        camera_id: str = "default",
        pipeline: Optional[SurveillancePipeline] = None,
        on_result: Optional[ResultCallback] = None,
        zones: Optional[List[Zone]] = None,
        config: Optional[StreamConfig] = None,
        pipeline_config: Optional[PipelineConfig] = None,
        drop_frames: bool = True,
    ) -> None:
        self.stream_url = stream_url
        self.camera_id = camera_id
        self.pipeline_config = pipeline_config or DEFAULT_CONFIG
        self.pipeline = pipeline or SurveillancePipeline.get_instance(self.pipeline_config)
        self.on_result = on_result
        self.zones = zones or []
        self.config = config or self.pipeline_config.stream
        self.drop_frames = drop_frames

        self._cap = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.RLock()
        self._connected = threading.Event()
        self._results: List[PipelineResult] = []
        self._max_results_buffer = 100
        self.stats = StreamStats(started_at=time.time())

        # Target interval between processed frames.
        self._frame_interval = 1.0 / max(1, self.config.target_fps)

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        """Start processing the stream in a background thread."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("StreamProcessor for %s already running", self.camera_id)
            return
        self._stop_event.clear()
        self.stats = StreamStats(started_at=time.time())
        self._thread = threading.Thread(
            target=self._process_stream,
            name=f"stream-{self.camera_id}",
            daemon=True,
        )
        self._thread.start()
        logger.info("StreamProcessor started for camera %s", self.camera_id)

    def stop(self, timeout: float = 10.0) -> None:
        """Signal the background thread to stop and wait briefly."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        self._release_capture()
        self._thread = None
        logger.info("StreamProcessor stopped for camera %s", self.camera_id)

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def is_connected(self) -> bool:
        return self._connected.is_set()

    # ------------------------------------------------------------------ #
    # Result queue
    # ------------------------------------------------------------------ #
    def drain(self) -> List[PipelineResult]:
        """Return and clear any buffered results (for polling consumers)."""
        with self._lock:
            results = list(self._results)
            self._results.clear()
            return results

    def set_on_result(self, callback: ResultCallback) -> None:
        self.on_result = callback

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _open_capture(self) -> bool:
        """Open the underlying OpenCV capture, trying the configured transport."""
        import cv2

        url = self.stream_url
        if url.lower().startswith("rtsp"):
            # Prefer the configured transport (tcp is more robust over WAN).
            if self.config.transport.lower() == "tcp":
                url = url + ("&" if "?" in url else "?") + "rtsp_transport=tcp"
                # cv2.VideoCapture supports env/OPENCV_FFMPEG_CAPTURE_OPTIONS
                # for rtsp_transport; setting it via CAP_PROP works on some builds.
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if self.config.buffer_size > 0:
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, self.config.buffer_size)
            except Exception:  # pragma: no cover
                pass
        if not cap.isOpened():
            self._cap = None
            self._connected.clear()
            return False
        self._cap = cap
        self._connected.set()
        return True

    def _release_capture(self) -> None:
        cap = self._cap
        self._cap = None
        self._connected.clear()
        if cap is not None:
            try:
                cap.release()
            except Exception:  # pragma: no cover
                pass

    # ------------------------------------------------------------------ #
    def _process_stream(self) -> None:
        """Main loop: connect, read frames at target FPS, run pipeline."""
        attempts = 0
        max_attempts = self.config.max_reconnect_attempts
        last_process_time = 0.0

        while not self._stop_event.is_set():
            # (Re)connect.
            if self._cap is None:
                if max_attempts and attempts >= max_attempts:
                    logger.error(
                        "Max reconnect attempts (%d) reached for %s; giving up",
                        max_attempts,
                        self.camera_id,
                    )
                    return
                if not self._open_capture():
                    attempts += 1
                    self.stats.reconnects += 1
                    logger.warning(
                        "Connection failed for %s (attempt %d); retrying in %.1fs",
                        self.camera_id,
                        attempts,
                        self.config.reconnect_delay,
                    )
                    if self._stop_event.wait(timeout=self.config.reconnect_delay):
                        return
                    continue
                attempts = 0
                logger.info("Connected to stream %s", self.camera_id)

            # Throttle to the target FPS.
            now = time.perf_counter()
            elapsed = now - last_process_time
            if elapsed < self._frame_interval:
                if self._stop_event.wait(timeout=self._frame_interval - elapsed):
                    return
                continue

            # Read the latest frame. When dropping frames, drain the
            # buffer so we always process the freshest image.
            frame = self._read_latest_frame()
            if frame is None:
                self.stats.errors += 1
                logger.warning("Frame read failed for %s; reconnecting", self.camera_id)
                self._release_capture()
                continue

            self.stats.frames_captured += 1
            self.stats.last_frame_at = time.time()
            last_process_time = time.perf_counter()

            try:
                result = self.pipeline.process(
                    frame, camera_id=self.camera_id, zones=self.zones
                )
            except Exception:
                self.stats.errors += 1
                logger.exception("Pipeline failure for %s", self.camera_id)
                continue

            self.stats.frames_processed += 1
            self._update_fps()

            # Emit / buffer.
            if self.on_result is not None:
                try:
                    self.on_result(result, frame)
                except Exception:  # pragma: no cover
                    logger.exception("on_result callback raised for %s", self.camera_id)
            else:
                with self._lock:
                    self._results.append(result)
                    if len(self._results) > self._max_results_buffer:
                        # Drop oldest.
                        del self._results[: len(self._results) - self._max_results_buffer]

    # ------------------------------------------------------------------ #
    def _read_latest_frame(self):
        """Read a frame, optionally draining buffered frames for freshness."""
        cap = self._cap
        if cap is None:
            return None

        if self.drop_frames:
            # Grab (without retrieve) to advance the buffer quickly, then
            # retrieve the last grabbed frame.
            grabbed = False
            for _ in range(self.config.buffer_size + 1):
                ok = cap.grab()
                if not ok:
                    break
                grabbed = True
            if not grabbed:
                return None
            ret, frame = cap.retrieve()
        else:
            ret, frame = cap.read()
            if not ret:
                return None
        return frame if ret else None

    # ------------------------------------------------------------------ #
    def _update_fps(self) -> None:
        elapsed = time.time() - self.stats.started_at
        if elapsed > 0:
            self.stats.last_fps = self.stats.frames_processed / elapsed
