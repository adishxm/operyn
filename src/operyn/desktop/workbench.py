#!/usr/bin/env python3
"""P015 chat & task workbench with ordered streaming chunk assembly and cancel."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ChatMessage:
    role: str
    content: str
    seq_received: list[int] = field(default_factory=list)
    status: str = "COMPLETE"


class WorkbenchSession:
    def __init__(self) -> None:
        self.messages: list[ChatMessage] = []
        self._active: ChatMessage | None = None

    def submit_prompt(self, text: str) -> ChatMessage:
        if not text or not text.strip():
            raise ValueError("Prompt cannot be empty")
        if self._active is not None:
            raise RuntimeError("Active stream in progress; cancel or finish first")
        msg = ChatMessage(role="user", content=text.strip())
        self.messages.append(msg)
        self._active = ChatMessage(role="assistant", content="", status="STREAMING")
        self.messages.append(self._active)
        return msg

    def append_chunk(self, seq: int, data: str) -> None:
        if self._active is None or self._active.status != "STREAMING":
            raise RuntimeError("No active streaming response")
        if self._active.seq_received and seq != self._active.seq_received[-1] + 1:
            raise ValueError(f"Out-of-order chunk seq={seq}")
        self._active.seq_received.append(seq)
        self._active.content += data

    def finish_stream(self) -> ChatMessage:
        if self._active is None:
            raise RuntimeError("No active stream")
        self._active.status = "COMPLETE"
        done = self._active
        self._active = None
        return done

    def cancel_stream(self) -> ChatMessage:
        if self._active is None:
            raise RuntimeError("No active stream")
        self._active.status = "CANCELLED"
        done = self._active
        self._active = None
        return done
