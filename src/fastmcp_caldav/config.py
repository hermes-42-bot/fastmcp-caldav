"""FastMCP CalDAV server configuration models."""

import os
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CalDAVAccount(BaseModel):
    """Represents a single CalDAV account configuration parsed from an env variable."""

    short_name: str = Field(description="Short identifier for this calendar/account")
    access_level: Literal["ro", "rw"] = Field(
        description="Access level: 'ro' for read-only, 'rw' for read-write"
    )
    url: str = Field(description="CalDAV server, principal, or calendar URL")
    username: str = Field(description="Authentication username")
    password: str = Field(description="Authentication password")
    description: str = Field(description="Human-readable description")

    @field_validator("access_level", mode="before")
    @classmethod
    def _validate_access(cls, v: str) -> str:
        v = str(v).strip().lower()
        if v not in ("ro", "rw"):
            raise ValueError("access_level must be 'ro' or 'rw'")
        return v


class AppConfig(BaseModel):
    """Application configuration aggregating all CalDAV accounts from environment variables."""

    accounts: list[CalDAVAccount] = Field(default_factory=list)

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Parse numbered CALDAV_ACCOUNT_N environment variables.

        Expected format per variable::

            SHORT_NAME|ACCESS_LEVEL|URL|USERNAME|PASSWORD|DESCRIPTION

        Raises:
            ValueError: if any variable does not contain exactly six pipe-separated parts.
        """
        accounts: list[CalDAVAccount] = []
        for i in range(1, 100):  # pragmatic upper bound
            env_name = f"CALDAV_ACCOUNT_{i}"
            raw = os.environ.get(env_name)
            if raw is None:
                break
            parts = [p.strip() for p in raw.split("|")]
            if len(parts) != 6:
                raise ValueError(
                    f"{env_name} has {len(parts)} parts, expected exactly 6 "
                    f"(short_name|access_level|url|username|password|description)"
                )
            accounts.append(
                CalDAVAccount(
                    short_name=parts[0],
                    access_level=parts[1],
                    url=parts[2],
                    username=parts[3],
                    password=parts[4],
                    description=parts[5],
                )
            )
        return cls(accounts=accounts)


# ---------------------------------------------------------------------------
# Tool-level pydantic models
# ---------------------------------------------------------------------------

class CalendarInfo(BaseModel):
    """Public metadata about a configured calendar returned by list_calendars."""

    short_name: str = Field(description="Configured short name")
    description: str = Field(description="Human-readable description")
    access_level: Literal["ro", "rw"] = Field(description="Read-only or read-write")


class GetEventsInput(BaseModel):
    """Input schema for the get_events tool."""

    start_date: str = Field(description="Start date in ISO format (YYYY-MM-DD)")
    end_date: str = Field(description="End date in ISO format (YYYY-MM-DD)")

    @field_validator("start_date", "end_date")
    @classmethod
    def _check_iso_date(cls, v: str) -> str:
        """Validate that the string is a parseable ISO date."""
        try:
            datetime.strptime(v, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError(f"expected YYYY-MM-DD, got {v!r}") from exc
        return v


class EventInfo(BaseModel):
    """Output schema for a single calendar event returned by get_events."""

    calendar: str = Field(description="Short name of the calendar/account this event belongs to")
    summary: str = Field(description="Event title / summary")
    start: str = Field(description="Event start date/time in ISO format")
    end: str | None = Field(default=None, description="Event end date/time in ISO format")
    description: str | None = Field(default=None, description="Event description")
    location: str | None = Field(default=None, description="Event location")
    uid: str | None = Field(default=None, description="Event unique identifier")


class AddEventInput(BaseModel):
    """Input schema for the add_event tool."""

    calendar: str = Field(description="Short name of the target calendar (must be rw)")
    summary: str = Field(description="Event title / summary")
    start: str = Field(
        description="Event start as ISO date/time (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)"
    )
    end: str = Field(
        description="Event end as ISO date/time (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)"
    )
    description: str | None = Field(default=None, description="Event description")
    location: str | None = Field(default=None, description="Event location")

    @field_validator("start", "end")
    @classmethod
    def _check_iso_datetime(cls, v: str) -> str:
        """Validate that the string is a parseable ISO date or datetime."""
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                datetime.strptime(v, fmt)
                return v
            except ValueError:
                continue
        raise ValueError(f"expected YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS, got {v!r}")


class AddEventResult(BaseModel):
    """Output schema for the add_event tool."""

    success: bool = Field(description="Whether the event was created successfully")
    message: str = Field(description="Human-readable status message")
    uid: str | None = Field(default=None, description="UID of the created event")
