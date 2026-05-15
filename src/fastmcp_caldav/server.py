"""FastMCP server exposing CalDAV calendar tools."""

from datetime import date, datetime, time, timedelta
from typing import Any

import caldav
from fastmcp import FastMCP

from fastmcp_caldav.config import (
    AddEventInput,
    AddEventResult,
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


def _parse_start_end(value: str) -> datetime | date:
    """Parse an ISO string to datetime or date."""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return datetime.strptime(value, "%Y-%m-%d").date()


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
def add_event(params: AddEventInput) -> AddEventResult:
    """Create a new event on a specific writable CalDAV calendar.

    The target calendar must be configured with ``rw`` access level.
    The event is created on the first discovered calendar for the
    matching account.

    Args:
        params: Pydantic model containing ``calendar``, ``summary``,
            ``start``, ``end``, plus optional ``description`` and ``location``.
            ``start`` and ``end`` accept ``YYYY-MM-DD`` (all-day) or
            ``YYYY-MM-DDTHH:MM:SS`` (timed).

    Returns:
        An ``AddEventResult`` with ``success``, ``message``, and ``uid``.
    """
    # Locate the account by short name
    account = next((a for a in _config.accounts if a.short_name == params.calendar), None)
    if account is None:
        return AddEventResult(
            success=False,
            message=f"Calendar '{params.calendar}' not found in configuration",
        )

    if account.access_level != "rw":
        return AddEventResult(
            success=False,
            message=f"Calendar '{params.calendar}' is read-only",
        )

    # Parse timestamps
    try:
        dtstart = _parse_start_end(params.start)
        dtend = _parse_start_end(params.end)
    except ValueError as exc:
        return AddEventResult(success=False, message=f"Invalid date format: {exc}")

    try:
        client = caldav.DAVClient(
            url=account.url,
            username=account.username,
            password=account.password,
        )

        # Discover calendars via the principal
        principal = client.principal()
        calendars = principal.calendars()

        # Fallback: treat the configured URL as a direct calendar path
        if not calendars:
            try:
                calendars = [caldav.Calendar(client=client, url=account.url)]
            except Exception:
                pass

        if not calendars:
            return AddEventResult(
                success=False,
                message=f"No calendars found for account '{params.calendar}'",
            )

        calendar = calendars[0]

        kwargs: dict[str, Any] = {
            "dtstart": dtstart,
            "dtend": dtend,
            "summary": params.summary,
        }
        if params.description:
            kwargs["description"] = params.description
        if params.location:
            kwargs["location"] = params.location

        event = calendar.add_event(**kwargs)
        uid = event.id
        return AddEventResult(
            success=True,
            message="Event created successfully",
            uid=uid,
        )

    except Exception as e:
        return AddEventResult(
            success=False,
            message=f"Failed to create event on '{params.calendar}': {e}",
        )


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
