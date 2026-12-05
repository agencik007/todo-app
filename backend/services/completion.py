"""
Completion time - works out what a todo's completed_at becomes after a write.
"""

from datetime import datetime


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
    later (offline changes). A time in the future means a wrong device clock;
    it is replaced rather than rejected, so the queued change isn't lost.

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
        return min(requested, now)
    if was_completed:
        return current
    return now
