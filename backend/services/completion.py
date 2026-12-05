"""
Completion time - works out what a todo's completed_at becomes after a write.
"""

from datetime import UTC, datetime

# Nothing was completed in this app before then; an older time means a reset
# device clock, and one near year 1 can't even be read back from the database.
EARLIEST_COMPLETED_AT = datetime(2000, 1, 1, tzinfo=UTC)


def resolve_completed_at(
    *,
    was_completed: bool,
    completed: bool,
    current: datetime | None,
    requested: datetime | None,
    now: datetime,
) -> datetime | None:
    """
    Work out the completion time of a todo that is written with a completed flag.

    The client sends the time of the click, which may reach the server much
    later (offline changes). A time in the future or before
    EARLIEST_COMPLETED_AT means a wrong device clock; it is replaced rather than
    rejected, so the queued change isn't lost.

    Args:
        was_completed: Whether the stored todo is already completed.
        completed: The completed flag being written.
        current: The stored completion time, if any.
        requested: The completion time sent by the client, if any (aware).
        now: The server time (aware).

    Returns:
        datetime | None: The completion time to store. A todo completed before
        this was recorded keeps None; the time is never guessed afterwards.
    """
    if not completed:
        return None
    if requested is not None:
        # Compared as sent: converting a year-1 time to UTC would overflow.
        return requested if EARLIEST_COMPLETED_AT <= requested <= now else now
    if was_completed:
        return current
    return now
