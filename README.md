# CertPatrol Orchestrator

Regex monitoring platform for certificate transparency domains using [certstream-server-go] over WebSocket, with project-based storage and a modern web interface.

## Features

- **Shared WebSocket Ingestion**: One Certstream connection feeds all active searches
- **Project Management**: Organize searches into projects
- **Web UI**: Modern, responsive web interface for managing everything
- **Real-time Monitoring**: Live dashboard showing active searches and recent discoveries
- **Database Storage**: All results persistently stored in SQLite
- **CLI Interface**: Command-line tools for automation
- **Risk Classification**: Inline phishing heuristics with severity scoring and keyword highlights
- **Regex Per Search**: Each active search applies its own regex and stores only matches

## Architecture

Certlogs now acts as a stream matcher platform that:
1. Connects to certstream-server-go (`/domains-only`) through one shared WebSocket client
2. Receives domain events continuously
3. Applies regex matching for each active search
4. Stores matching domains in a centralized database (linked to the matching search/project)
5. Provides a web UI and CLI for management and monitoring

## Docker Compose (Full Stack)

You can run the full stack (certstream-server-go + Certlogs UI/API) with one command using the compose file in this folder (`ctlogs/docker-compose.yml`).

```bash
cd ctlogs
docker compose up -d --build
```

Services:

- Certstream websocket server: `http://127.0.0.1:8080`
- Manager UI/API: `http://127.0.0.1:8082`

Useful commands:

```bash
# Follow logs
docker compose logs -f certstream
docker compose logs -f manager

# Stop everything
docker compose down

# Stop and remove volumes (WARNING: deletes manager SQLite data)
docker compose down -v
```

Persistence:

- Manager database is stored in a Docker volume (`manager_data`) mounted at `/data/certpatrol_manager.db` inside the manager container.
- certstream runs from the upstream Docker image and streams websocket events to the manager over the internal compose network.

## Web UI

The web interface provides:

- **Dashboard**: Overview of projects, active searches, and recent results
- **Projects**: Create, view, and delete projects
- **Searches**: Manage searches within projects (create, start, stop, delete)
- **Results**: View discovered domains with pagination

### Search Creation Options

When creating a search, you can configure:

- **Search Name**: Descriptive name for the search
- **Regex Pattern**: Regular expression to match domain names
- **Match base domains only (eTLD+1)**: Optional filter to match only base domains (e.g., example.co.uk instead of subdomain.example.co.uk)

The matcher runs against incoming Certstream domain events and stores only matching domains.

## Configuration

Environment variables:

- `MANAGER_HOST`: Web server host (default: 127.0.0.1)
- `MANAGER_PORT`: Web server port (default: 8080)
- `MANAGER_DEBUG`: Enable debug mode (default: False)
- `MAX_CONCURRENT_SEARCHES`: Max active searches (default: 20)
- `CERTSTREAM_WS_URL`: Certstream WebSocket URL (default: `ws://127.0.0.1:8080/domains-only`)
- `CERTSTREAM_WS_PING_INTERVAL`: Ping interval in seconds (default: `30`)
- `CERTSTREAM_RECONNECT_DELAY`: Reconnect delay in seconds after disconnects (default: `3.0`)
- `CERTPATROL_CMD`: Legacy variable kept for backwards compatibility (not used in WebSocket mode)

## Requirements

- Python 3.8+
- Running certstream-server-go instance (or compatible Certstream endpoint)
- Flask 3.0+
- SQLAlchemy 2.0+

## Database Schema

**projects**: Project metadata
- id, name, description, created_at

**searches**: Search configurations
- id, project_id, name, pattern, ct_logs
- batch_size, poll_sleep, min_poll_sleep, max_poll_sleep, max_memory_mb
- etld1, verbose, quiet_warnings, quiet_parse_errors, debug_all
- checkpoint_prefix, status, pid, created_at

**results**: Discovered domains
- id, search_id, domain, discovered_at

## How It Works

1. Manager opens one WebSocket connection to certstream-server-go (`/domains-only`)
2. Active searches register their regex patterns in-memory
3. For each domain event, all active regexes are evaluated
4. Matching domains are saved to database under the corresponding `search_id`
5. Domains are scored using phishing heuristics (entropy, keywords, lookalike detection)
6. Web UI and API read stored results with risk metadata and filters

## Risk Classification

CertPatrol Orchestrator bundles a lightweight phishing classifier inspired by [catch_phishing](https://github.com/x0rz/phishing_catcher) (credit to @x0rz). Each discovered domain is enriched with:

- **Score**: Aggregated heuristics (entropy, suspicious keywords, TLD patterns, Levenshtein lookalikes, hyphen/subdomain depth)
- **Risk level**: `critical`, `high`, `medium`, `low`, or `unknown` (score < 65)
- **Matched metadata**: Top keyword/TLD contributors for non-`unknown` results

You can filter classifications via the Web UI controls or from the CLI:

```bash
certpatrol-orch results <search_id> --min-score 80 --risk high
```

### Customising heuristics

- Default rules live in `manager/data/suspicious.yaml`. Copy it and tweak keyword weights, TLDs, or thresholds as needed.
- Point the orchestrator at a custom rules file by setting `MANAGER_RULES_PATH=/path/to/your_rules.yaml` before starting the server.
- YAML changes are hot-reloaded (mtime check) without restarting the process.

If you have Python-Levenshtein installed it will be used automatically; otherwise the bundled RapidFuzz fallback keeps scoring online.

## API Endpoints

REST API available at `/api/*`:

- `GET /api/projects` - List projects
- `POST /api/projects` - Create project
- `GET /api/projects/<id>/searches` - List searches
- `POST /api/searches` - Create search
- `POST /api/searches/<id>/start` - Start search
- `POST /api/searches/<id>/stop` - Stop search
- `GET /api/searches/<id>/results` - Get results
- `GET /api/status` - System status

## License

MIT License — see [LICENSE](https://github.com/ToritoIO/CertPatrol-Orchestrator/blob/main/LICENSE) file for details.
