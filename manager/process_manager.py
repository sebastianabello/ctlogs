"""
Process manager for matching Certstream websocket events against active searches.
"""
import re
import threading
from typing import Dict, Optional

from tld import get_tld

from .classifier import get_classifier
from .certstream_client import CertstreamClient
from .config import (
    CERTSTREAM_RECONNECT_DELAY,
    CERTSTREAM_WS_PING_INTERVAL,
    CERTSTREAM_WS_URL,
    MAX_CONCURRENT_SEARCHES,
)
from .database import db


class SearchProcess:
    """Represents one active regex subscription on top of Certstream."""

    def __init__(
        self,
        search_id: int,
        pattern: str,
        ct_logs: str = None,
        batch_size: int = 256,
        poll_sleep: float = 3.0,
        min_poll_sleep: float = 1.0,
        max_poll_sleep: float = 60.0,
        max_memory_mb: int = 100,
        etld1: bool = False,
        verbose: bool = False,
        quiet_warnings: bool = True,
        quiet_parse_errors: bool = False,
        debug_all: bool = False,
        checkpoint_prefix: str = None,
    ):
        self.search_id = search_id
        self.pattern = pattern
        self.ct_logs = ct_logs
        self.batch_size = batch_size
        self.poll_sleep = poll_sleep
        self.min_poll_sleep = min_poll_sleep
        self.max_poll_sleep = max_poll_sleep
        self.max_memory_mb = max_memory_mb
        self.etld1 = etld1
        self.verbose = verbose
        self.quiet_warnings = quiet_warnings
        self.quiet_parse_errors = quiet_parse_errors
        self.debug_all = debug_all
        self.checkpoint_prefix = checkpoint_prefix
        self.process = None  # kept for API compatibility with UI responses
        self.running = False
        self.classifier = get_classifier()
        self.regex = self._compile_pattern(pattern)

    def start(self):
        """Mark search as running."""
        if self.running:
            return False
        self.running = True
        db.update_search_status(self.search_id, "running", None)
        return True

    def stop(self):
        """Stop the search subscription."""
        if not self.running:
            return False

        self.running = False
        db.update_search_status(self.search_id, "stopped", None)
        return True

    def is_alive(self) -> bool:
        """Check if subscription is active."""
        return self.running

    def handle_domains(self, domains):
        """Apply regex matching and store matching domains in the database."""
        if not self.running:
            return

        for domain in dict.fromkeys(domains):
            target = self._to_etld1(domain) if self.etld1 else domain
            if not target:
                continue

            if not self.regex.search(target):
                continue

            classification = None
            try:
                classification = self.classifier.classify(domain)
            except Exception as err:
                print(f"Classification error for {domain}: {err}")

            try:
                db.add_result(
                    self.search_id,
                    domain,
                    score=classification.score if classification else None,
                    risk_level=classification.risk if classification else None,
                    matched_keyword=classification.matched_keyword if classification else None,
                    matched_tld=classification.matched_tld if classification else None,
                    classification=classification.to_record() if classification else None,
                )
            except Exception as err:
                print(f"Error saving result: {err}")

    def _compile_pattern(self, pattern: str):
        try:
            return re.compile(pattern, re.IGNORECASE)
        except re.error as err:
            raise ValueError(f"Invalid regex pattern '{pattern}': {err}") from err

    def _to_etld1(self, domain: str) -> str:
        try:
            parsed = get_tld(domain, as_object=True, fail_silently=True, fix_protocol=True)
        except Exception:
            return domain

        if not parsed or not getattr(parsed, "domain", None) or not getattr(parsed, "tld", None):
            return domain

        return f"{parsed.domain}.{parsed.tld}".lower()


class ProcessManager:
    """Manages active search subscriptions over one shared websocket."""

    def __init__(self):
        self.processes: Dict[int, SearchProcess] = {}
        self.lock = threading.Lock()
        self.stream_client = CertstreamClient(
            ws_url=CERTSTREAM_WS_URL,
            ping_interval=CERTSTREAM_WS_PING_INTERVAL,
            reconnect_delay=CERTSTREAM_RECONNECT_DELAY,
        )

    def start_search(self, search_id: int) -> bool:
        """Start a search subscription."""
        with self.lock:
            if search_id in self.processes and self.processes[search_id].is_alive():
                return False

            active_count = sum(1 for p in self.processes.values() if p.is_alive())
            if active_count >= MAX_CONCURRENT_SEARCHES:
                raise Exception(f"Maximum concurrent searches ({MAX_CONCURRENT_SEARCHES}) reached")

            search = db.get_search(search_id)
            if not search:
                raise Exception(f"Search {search_id} not found")

            process = SearchProcess(
                search_id=search.id,
                pattern=search.pattern,
                ct_logs=search.ct_logs,
                batch_size=search.batch_size,
                poll_sleep=search.poll_sleep,
                min_poll_sleep=search.min_poll_sleep,
                max_poll_sleep=search.max_poll_sleep,
                max_memory_mb=search.max_memory_mb,
                etld1=bool(search.etld1),
                verbose=bool(search.verbose),
                quiet_warnings=bool(search.quiet_warnings),
                quiet_parse_errors=bool(search.quiet_parse_errors),
                debug_all=bool(search.debug_all),
                checkpoint_prefix=search.checkpoint_prefix
            )

            try:
                process.start()
                self.processes[search_id] = process
                self.stream_client.subscribe(search_id, process.handle_domains)
                self.stream_client.start()
            except Exception:
                self.stream_client.unsubscribe(search_id)
                self.processes.pop(search_id, None)
                raise

            return True

    def stop_search(self, search_id: int) -> bool:
        """Stop a search subscription."""
        with self.lock:
            if search_id not in self.processes:
                return False

            process = self.processes[search_id]
            self.stream_client.unsubscribe(search_id)
            result = process.stop()

            del self.processes[search_id]

            if not self.processes:
                self.stream_client.stop()

            return result

    def get_status(self, search_id: int) -> Optional[str]:
        """Get current status of a search."""
        with self.lock:
            if search_id in self.processes:
                process = self.processes[search_id]
                if process.is_alive():
                    return "running"
                else:
                    return "stopped"

            search = db.get_search(search_id)
            return search.status if search else None

    def list_active_searches(self) -> Dict[int, dict]:
        """List all active search subscriptions."""
        with self.lock:
            active = {}
            for search_id, process in self.processes.items():
                if process.is_alive():
                    search = db.get_search(search_id)
                    if search:
                        active[search_id] = {
                            "name": search.name,
                            "pattern": search.pattern,
                            "pid": None,
                            "status": "running"
                        }
            return active

    def cleanup_dead_processes(self):
        """Remove stopped subscriptions from tracking."""
        with self.lock:
            dead = [sid for sid, proc in self.processes.items() if not proc.is_alive()]
            for search_id in dead:
                self.stream_client.unsubscribe(search_id)
                del self.processes[search_id]

            if not self.processes:
                self.stream_client.stop()

    def stop_all(self):
        """Stop all active subscriptions."""
        with self.lock:
            for search_id in list(self.processes.keys()):
                try:
                    self.stream_client.unsubscribe(search_id)
                    self.processes[search_id].stop()
                except Exception as e:
                    print(f"Error stopping search {search_id}: {e}")

            self.processes.clear()
            self.stream_client.stop()


# Global process manager instance
process_manager = ProcessManager()
