"""
Configuration settings for CertPatrol Orchestrator
"""
import os

# Base directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Database
DATABASE_PATH = os.path.join(BASE_DIR, "certpatrol_manager.db")

# Legacy CertPatrol command (kept for backwards compatibility in older deployments)
CERTPATROL_CMD = os.environ.get("CERTPATROL_CMD", "certpatrol")

# Certstream websocket ingestion
CERTSTREAM_WS_URL = os.environ.get("CERTSTREAM_WS_URL", "ws://127.0.0.1:8080/domains-only")
CERTSTREAM_WS_PING_INTERVAL = int(os.environ.get("CERTSTREAM_WS_PING_INTERVAL", 30))
CERTSTREAM_RECONNECT_DELAY = float(os.environ.get("CERTSTREAM_RECONNECT_DELAY", 3.0))

# Flask settings
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
HOST = os.environ.get("MANAGER_HOST", "127.0.0.1")
PORT = int(os.environ.get("MANAGER_PORT", 8080))  # Changed from 5000 (conflicts with AirPlay on macOS)
DEBUG = os.environ.get("MANAGER_DEBUG", "False").lower() == "true"

# Process management
MAX_CONCURRENT_SEARCHES = int(os.environ.get("MAX_CONCURRENT_SEARCHES", 20))

