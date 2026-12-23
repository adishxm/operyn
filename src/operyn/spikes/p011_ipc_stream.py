#!/usr/bin/env python3
"""P011 authenticated localhost IPC and ordered chunk streaming spike.

Binds strictly to 127.0.0.1 (ephemeral port). Rejects unauthorized clients,
streams ordered sequence-numbered chunks, supports cancellation, disconnect,
and reconnect from last_seq.
"""
from __future__ import annotations

import hmac
import json
import secrets
import socket
import threading


class LocalRunnerIPCServer:
    def __init__(self, auth_token: str | None = None):
        self.auth_token = auth_token or secrets.token_hex(16)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self.port: int = self._sock.getsockname()[1]
        self._sock.listen(8)
        self._sock.settimeout(0.2)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        self._sock.close()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(2.0)
            f = conn.makefile("rwb")
            try:
                raw = f.readline()
                if not raw:
                    return
                req = json.loads(raw.decode("utf-8"))
                tok = str(req.get("token", ""))
                if not hmac.compare_digest(tok, self.auth_token):
                    f.write((json.dumps({"error": "UNAUTHORIZED"}) + "\n").encode("utf-8"))
                    f.flush()
                    return
                chunks = list(req.get("chunks", ["alpha", "beta", "gamma", "delta"]))
                start_seq = int(req.get("resume_from", 0))
                cancel_after = req.get("cancel_after")
                for seq in range(start_seq, len(chunks)):
                    if cancel_after is not None and seq >= int(cancel_after):
                        f.write((json.dumps({"event": "CANCELLED", "seq": seq}) + "\n").encode("utf-8"))
                        f.flush()
                        return
                    f.write((json.dumps({"event": "CHUNK", "seq": seq, "data": chunks[seq]}) + "\n").encode("utf-8"))
                    f.flush()
                f.write((json.dumps({"event": "DONE", "total": len(chunks)}) + "\n").encode("utf-8"))
                f.flush()
            except (OSError, ValueError):
                return


def call_runner(port: int, token: str, chunks: list[str] | None = None, resume_from: int = 0, cancel_after: int | None = None) -> list[dict]:
    req: dict = {"token": token, "resume_from": resume_from}
    if chunks is not None:
        req["chunks"] = chunks
    if cancel_after is not None:
        req["cancel_after"] = cancel_after
    events: list[dict] = []
    with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
        sock.sendall((json.dumps(req) + "\n").encode("utf-8"))
        with sock.makefile("rb") as f:
            for line in f:
                events.append(json.loads(line.decode("utf-8")))
    return events
