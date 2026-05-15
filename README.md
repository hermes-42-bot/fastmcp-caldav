# FastMCP CalDAV Server

A [FastMCP](https://github.com/jlowin/fastmcp) server that exposes tools to query and manage multiple remote CalDAV calendars. Configuration is entirely environment-driven so no config files are required.

## Features

- **Multi-account**: Supports any number of CalDAV accounts via numbered environment variables.
- **Secure config**: Credentials are parsed once at startup and never exposed through MCP tools.
- **Pydantic validation**: All inputs and outputs are strongly typed with Pydantic models.
- **Three MCP tools**:
  - `list_calendars` — returns configured calendars (name, description, access level).
  - `get_events` — retrieves and aggregates events across all accounts for a given date range.
  - `add_event` — creates a new event on a specific writable calendar.

## Installation

Requires **uv**.

### Clone and run locally

```bash
git clone https://github.com/hermes-42-bot/fastmcp-caldav.git
cd fastmcp-caldav
uv sync
```

### Run without cloning (uvx)

`uvx` can execute the package directly from the repository (uses the bundled `uv.lock`):

```bash
# From the git repository
uvx --from git+https://github.com/hermes-42-bot/fastmcp-caldav fastmcp-caldav

# Or install as a uv tool
uv tool install git+https://github.com/hermes-42-bot/fastmcp-caldav
fastmcp-caldav
```

## Configuration

Set one or more numbered environment variables before starting the server:

```bash
export CALDAV_ACCOUNT_1="Work|rw|https://cal.example.com/dav/user/|alice|secret|My Work Calendar"
export CALDAV_ACCOUNT_2="Personal|ro|https://nextcloud.example.com/remote.php/dav/calendars/alice/personal/|alice|secret|Personal Stuff"
```

### Format

Each variable must contain **exactly six fields** separated by a pipe (`|`):

| Field | Description |
|-------|-------------|
| 1 | **Short Name** — identifier used in tool outputs |
| 2 | **Access Level** — `ro` (read-only) or `rw` (read-write) |
| 3 | **Target URL** — CalDAV server, principal, or calendar URL |
| 4 | **Username** — authentication user |
| 5 | **Password** — authentication password |
| 6 | **Description** — human-readable description |

Variables are read in order (`CALDAV_ACCOUNT_1`, `CALDAV_ACCOUNT_2`, …) until a missing index is reached.

## Running the server

### stdio (for MCP clients like Claude Desktop)

```bash
uv run fastmcp-caldav
```

Or directly:

```bash
uv run python -m fastmcp_caldav.server
```

### SSE / HTTP (optional)

FastMCP supports HTTP/SSE transports natively. To run on a local port, edit `server.py` and change the `transport` argument or invoke programmatically.

## Tool reference

### `list_calendars`

Returns a list of configured calendars without exposing credentials.

**Output fields:**
- `short_name`
- `description`
- `access_level`

### `get_events`

Retrieves events from all configured accounts within a date range.

**Input:**
- `start_date` — ISO date string (`YYYY-MM-DD`)
- `end_date` — ISO date string (`YYYY-MM-DD`)

**Output fields per event:**
- `calendar` — short name of the source calendar/account
- `summary` — event title
- `start` — start date/time in ISO format
- `end` — end date/time in ISO format (optional)
- `description` — event description (optional)
- `location` — event location (optional)
- `uid` — unique identifier (optional)

### `add_event`

Creates a new event on a writable calendar. The target calendar must have `rw` access.

**Input:**
- `calendar` — short name of the target calendar
- `summary` — event title
- `start` — start date/time (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS`)
- `end` — end date/time (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS`)
- `description` — event description (optional)
- `location` — event location (optional)

**Output fields:**
- `success` — boolean indicating whether creation succeeded
- `message` — human-readable status or error message
- `uid` — UID of the created event on success (optional)

## Project layout

```
fastmcp-caldav/
├── pyproject.toml
├── README.md
├── uv.lock                 # fully pinned lock file (included)
└── src/
    └── fastmcp_caldav/
        ├── __init__.py
        ├── config.py      # Pydantic models + env parsing
        └── server.py      # FastMCP tools
```

## License

MIT
