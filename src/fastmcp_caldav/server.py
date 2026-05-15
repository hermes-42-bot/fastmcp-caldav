"""FastMCP server exposing CalDAV calendar tools."""

from datetime import date, datetime, time, timedelta
from typing import Any

import caldav
from fastmcp import FastMCP

from fastmcp_caldav.config import (
    AppConfig,
    CalendarInfo,
    EventInfo,
    GetEventsInput,
)

# ---------------------------------------------------------------------------
# Load configuration once at import time
# ---------------------------------------------------------------------------
_config = AppConfig.from_env()
mcp = FastMCP("caldav-server")


def _iso_format(dt: datetime | date | None) -> str | None:
    """Return ISO string for a date or datetime, or None if input is None."""
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    return dt.isoformat()


@mcp.tool()
def list_calendars() -> list[CalendarInfo]:
    """List all configured calendars without exposing credentials.

    Returns metadata for every CalDAV account parsed from the environment
    variables (short name, description, and access level).
    """
    return [
        CalendarInfo(
            short_name=acc.short_name,
            description=acc.description,
            access_level=acc.access_level,
        )
        for acc in _config.accounts
    ]


@mcp.tool()
def get_events(params: GetEventsInput) -> list[EventInfo]:
    """Retrieve and aggregate calendar events across all configured CalDAV accounts.

    For each configured account the server connects to the CalDAV endpoint,
 discovers available calendars, and searches for events that overlap with the
    inclusive date range [start_date, end_date].

    Args:
        params: Pydantic model containing ``start_date`` and ``end_date``
            as ISO strings (YYYY-MM-DD).

    Returns:
        A combined, chronologically sorted list of events. Each event carries
        the ``calendar`` field set to the configured short name of the account
        it was retrieved from.
    """
    # Convert validated ISO strings to date objects
    start: date = datetime.strptime(params.start_date, "%Y-%m-%d").date()
    end: date = datetime.strptime(params.end_date, "%Y-%m-%d").date()

    # CalDAV time-range filters are start-inclusive / end-exclusive.
    # Expand our inclusive human range to cover the full last day.
    start_dt = datetime.combine(start, time.min)
    end_dt = datetime.combine(end + timedelta(days=1), time.min)

    results: list[EventInfo] = []

    for account in _config.accounts:
        try:
            client = caldav.DAVClient(
                url=account.url,
                username=account.username,
                password=account.password,
            )

            # Discover calendars via the principal
            principal = client.principal()
            calendars = principal.calendars()

            # If the principal has no calendars, attempt to treat the URL itself
            # as a direct calendar path (some servers allow this).
            if not calendars:
                try:
                    calendar = caldav.Calendar(client=client, url=account.url)
                    calendars = [calendar]
                except Exception:
                    pass  # No calendars available for this account

            for calendar in calendars:
                try:
                    events = calendar.date_search(
                        start=start_dt,
                        end=end_dt,
                        expand=True,
                    )
                except Exception as e:
                    print(
                        f"Warning: failed to search calendar {calendar.url} "
                        f"for account {account.short_name}: {e}"
                    )
                    continue

                for event in events:
                    try:
                        ical = event.icalendar_instance
                        for component in ical.walk():
                            if component.name != "VEVENT":
                                continue

                            dtstart = component.get("dtstart")
                            dtend = component.get("dtend")

                            start_val = dtstart.dt if dtstart else None
                            end_val = dtend.dt if dtend else None

                            results.append(
                                EventInfo(
                                    calendar=account.short_name,
                                    summary=str(component.get("summary", "")),
                                    start=_iso_format(start_val) or "",
                                    end=_iso_format(end_val),
                                    description=str(component.get("description", "")) or None,
                                    location=str(component.get("location", "")) or None,
                                    uid=str(component.get("uid", "")) or None,
                                )
                            )
                    except Exception as e:
                        print(
                            f"Warning: failed to parse event for "
                            f"account {account.short_name}: {e}"
                        )
                        continue

        except Exception as e:
            print(f"Warning: failed to connect to account {account.short_name}: {e}")
            continue

    # Sort chronologically by start time
    results.sort(key=lambda e: e.start or "")
    return results


def main() -> None:
    """Run the FastMCP server over stdio (default MCP transport)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
