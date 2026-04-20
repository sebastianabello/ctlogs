"""
Shared Certstream websocket client used by all active searches.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Callable, Dict, Iterable, List

import websocket


DomainCallback = Callable[[List[str]], None]


class CertstreamClient:
    """Maintains one websocket connection and broadcasts incoming domains."""

    def __init__(self, ws_url: str, ping_interval: int = 30, reconnect_delay: float = 3.0):
        self.ws_url = ws_url
        self.ping_interval = max(5, int(ping_interval))
        self.reconnect_delay = max(0.5, float(reconnect_delay))

        self._thread = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._subscribers: Dict[int, DomainCallback] = {}

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop_event.set()

    def subscribe(self, subscriber_id: int, callback: DomainCallback):
        with self._lock:
            self._subscribers[subscriber_id] = callback

    def unsubscribe(self, subscriber_id: int):
        with self._lock:
            self._subscribers.pop(subscriber_id, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def _run(self):
        while not self._stop_event.is_set():
            ws = None
            try:
                ws = websocket.create_connection(self.ws_url, timeout=10)
                ws.settimeout(1.0)
                last_ping = time.monotonic()

                while not self._stop_event.is_set():
                    now = time.monotonic()
                    if now - last_ping >= self.ping_interval:
                        ws.ping("keepalive")
                        last_ping = now

                    try:
                        message = ws.recv()
                    except websocket.WebSocketTimeoutException:
                        continue

                    if message is None:
                        break

                    domains = _extract_domains(message)
                    if domains:
                        self._broadcast(domains)
            except Exception as err:
                print(f"Certstream websocket error: {err}")
            finally:
                if ws is not None:
                    try:
                        ws.close()
                    except Exception:
                        pass

            if not self._stop_event.is_set():
                time.sleep(self.reconnect_delay)

    def _broadcast(self, domains: List[str]):
        with self._lock:
            callbacks = list(self._subscribers.values())

        for callback in callbacks:
            try:
                callback(domains)
            except Exception as err:
                print(f"Subscriber callback failed: {err}")


def _extract_domains(message: object) -> List[str]:
    payload = _decode_json(message)
    if not payload:
        return []

    message_type = payload.get("message_type")
    data = payload.get("data")

    if message_type == "dns_entries" and isinstance(data, list):
        return _normalize_domains(data)

    if isinstance(data, dict):
        leaf_cert = data.get("leaf_cert") or {}
        domains = leaf_cert.get("all_domains") if isinstance(leaf_cert, dict) else None
        if isinstance(domains, list):
            return _normalize_domains(domains)

    return []


def _decode_json(message: object) -> dict:
    if isinstance(message, bytes):
        message = message.decode("utf-8", errors="ignore")

    if not isinstance(message, str):
        return {}

    try:
        payload = json.loads(message)
    except json.JSONDecodeError:
        return {}

    if isinstance(payload, dict):
        return payload
    return {}


def _normalize_domains(values: Iterable[object]) -> List[str]:
    domains = []
    for value in values:
        if not isinstance(value, str):
            continue

        domain = value.strip().lower()
        if domain.startswith("*."):
            domain = domain[2:]

        if not domain or "." not in domain or " " in domain:
            continue

        domains.append(domain)

    return domains
