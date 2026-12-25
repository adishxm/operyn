"""P079 live virtual desktop frame-stream transport & bounded workspace broker.

Preserves backwards compatibility with `DesktopStreamBroker.push_frame(ws_id, seq, w, h)`
and `select(ws_id)` while adding REAL encoded JPEG/PNG frame transport, SHA-256 frame
digests, measured FPS/latency telemetry, bounded back-pressure queues, and clear-on-disconnect
(so disconnected sessions honestly report NO_LIVE_STREAM rather than showing stale images).
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any


@dataclass
class StreamFrame:
    ws_id: str
    seq: int
    width: int
    height: int
    mime_type: str        # "image/jpeg" | "image/png" | "metadata/none"
    data: bytes           # Actual encoded guest frame bytes (empty for metadata-only P079 calls)
    sha256: str
    ts_ns: int
    latency_ms: float
    source_kind: str      # "BROWSER_CDP" | "GUEST_VNC" | "METADATA_FIXTURE"

    def meta(self) -> dict[str, Any]:
        return {
            "ws_id": self.ws_id,
            "seq": self.seq,
            "w": self.width,
            "h": self.height,
            "mime_type": self.mime_type,
            "bytes": len(self.data),
            "sha256": self.sha256,
            "ts_ns": self.ts_ns,
            "latency_ms": round(self.latency_ms, 2),
            "source_kind": self.source_kind,
        }


class DesktopStreamBroker:
    """Thread-safe bounded frame broker isolating per-workspace guest display streams."""

    def __init__(self, max_frames_per_ws: int = 8):
        self.max_frames_per_ws = max(1, int(max_frames_per_ws))
        self.selected: str | None = None
        self._lock = threading.Lock()
        self.frames: dict[str, list[dict[str, Any]]] = {}
        self._buffers: dict[str, deque[StreamFrame]] = {}
        self._dropped_frames: dict[str, int] = {}
        self._seq_counter: dict[str, int] = {}

    def push_frame(self, ws_id: str, seq: int, width: int, height: int) -> None:
        """Backwards-compatible metadata frame record (used by legacy P079 test)."""
        with self._lock:
            lst = self.frames.setdefault(ws_id, [])
            lst.append({"seq": seq, "w": width, "h": height})
            if len(lst) > self.max_frames_per_ws:
                del lst[:-self.max_frames_per_ws]

    def push_encoded_frame(
        self,
        ws_id: str,
        data: bytes,
        width: int,
        height: int,
        *,
        mime_type: str = "image/jpeg",
        latency_ms: float = 0.0,
        source_kind: str = "BROWSER_CDP",
    ) -> StreamFrame:
        """Store a real encoded guest frame in the bounded per-workspace ring buffer."""
        if not data:
            raise ValueError("Refusing to push empty frame bytes.")
        digest = hashlib.sha256(data).hexdigest()
        ts_ns = time.time_ns()
        with self._lock:
            seq = self._seq_counter.get(ws_id, 0) + 1
            self._seq_counter[ws_id] = seq
            frame = StreamFrame(
                ws_id=ws_id,
                seq=seq,
                width=int(width),
                height=int(height),
                mime_type=mime_type,
                data=data,
                sha256=digest,
                ts_ns=ts_ns,
                latency_ms=float(latency_ms),
                source_kind=source_kind,
            )
            buf = self._buffers.setdefault(ws_id, deque(maxlen=self.max_frames_per_ws))
            if len(buf) == buf.maxlen:
                self._dropped_frames[ws_id] = self._dropped_frames.get(ws_id, 0) + 1
            buf.append(frame)
            lst = self.frames.setdefault(ws_id, [])
            lst.append(frame.meta())
            if len(lst) > self.max_frames_per_ws:
                del lst[:-self.max_frames_per_ws]
            return frame

    def latest_frame(self, ws_id: str) -> StreamFrame | None:
        with self._lock:
            buf = self._buffers.get(ws_id)
            return buf[-1] if buf else None

    def measured_fps(self, ws_id: str) -> float:
        with self._lock:
            buf = self._buffers.get(ws_id)
            if not buf or len(buf) < 2:
                return 0.0
            span_s = (buf[-1].ts_ns - buf[0].ts_ns) / 1e9
            if span_s <= 0:
                return 0.0
            return round((len(buf) - 1) / span_s, 2)

    def stream_stats(self, ws_id: str) -> dict[str, Any]:
        with self._lock:
            buf = self._buffers.get(ws_id)
            if not buf:
                return {"live": False, "seq": 0, "fps": 0.0, "dropped": self._dropped_frames.get(ws_id, 0)}
            last = buf[-1]
            span_s = (buf[-1].ts_ns - buf[0].ts_ns) / 1e9 if len(buf) >= 2 else 0.0
            fps = round((len(buf) - 1) / span_s, 2) if span_s > 0 else 0.0
            return {
                "live": True,
                "seq": last.seq,
                "width": last.width,
                "height": last.height,
                "bytes": len(last.data),
                "sha256": last.sha256,
                "mime_type": last.mime_type,
                "latency_ms": round(last.latency_ms, 2),
                "source_kind": last.source_kind,
                "fps": fps,
                "buffered": len(buf),
                "dropped": self._dropped_frames.get(ws_id, 0),
            }

    def clear(self, ws_id: str) -> None:
        """Clear buffered frames on stop/disconnect so stale images are never shown as live."""
        with self._lock:
            self._buffers.pop(ws_id, None)
            self.frames.pop(ws_id, None)
            if self.selected == ws_id:
                self.selected = None

    def select(self, ws_id: str) -> dict[str, Any]:
        with self._lock:
            if ws_id not in self.frames or not self.frames[ws_id]:
                raise KeyError(f"No active stream for {ws_id}")
            self.selected = ws_id
            return self.frames[ws_id][-1]
