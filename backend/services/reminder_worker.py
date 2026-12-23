"""
Reminder worker - sends the task reminders that have come due.

Runs as its own process (`python -m services.reminder_worker`, the
`reminder-worker` compose service). Each pass claims the due rows first - sets
reminder_sent_at and commits - and only then sends, so a crash or a second
worker can never send a reminder twice. The price is at-most-once delivery: a
failed send is not retried.

Never log subscription endpoints or keys, addresses or task titles: counts only.
"""

import logging
import os
import signal
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from models.todo import Todo
from services.email_service import send_reminder_email
from services.push_service import (
    push_enabled,
    reminder_body,
    reminder_payload,
    send_to_user,
)
from services.reminders import (
    REMINDER_GRACE,
    WORKER_BATCH_SIZE,
    WORKER_INTERVAL_SECONDS,
)

logger = logging.getLogger(__name__)

# Touched after every pass; the compose healthcheck wants it younger than 120 s.
HEARTBEAT_PATH = Path("/tmp/reminder-worker.heartbeat")
# PostgreSQL errors meaning the schema lacks a table / column (an older release).
SCHEMA_MISSING_PGCODES = {"42P01", "42703"}


@dataclass(frozen=True)
class ReminderRunResult:
    """What one pass did, in rows. `sent` = handled with no channel failing."""

    sent: int
    skipped_stale: int
    failed: int
    partial: int = 0
    no_channel: int = 0

    @property
    def processed(self) -> int:
        """Count all claimed rows, including those without a destination."""
        return self.sent + self.failed + self.partial + self.no_channel


def skip_stale(db: Session, now: datetime) -> int:
    """
    Mark every reminder overdue by more than REMINDER_GRACE as handled.

    One UPDATE, so a backlog after downtime is cleared at once instead of in
    batches (the caller commits).

    Returns:
        int: Rows skipped.
    """
    skipped = (
        db.query(Todo)
        .filter(
            Todo.remind_at < now - REMINDER_GRACE,
            Todo.reminder_sent_at.is_(None),
            Todo.completed.is_(False),
        )
        .update({Todo.reminder_sent_at: now}, synchronize_session=False)
    )
    return skipped


def claim_due(db: Session, now: datetime, batch_size: int) -> list[Todo]:
    """
    Lock the next due reminders and mark them handled (the caller commits).

    FOR UPDATE SKIP LOCKED makes a second worker pass over rows another one
    holds, so concurrent workers never claim the same row.
    """
    todos = (
        db.query(Todo)
        .filter(
            Todo.remind_at <= now,
            Todo.reminder_sent_at.is_(None),
            Todo.completed.is_(False),
        )
        .order_by(Todo.remind_at)
        .options(selectinload(Todo.owner))
        .limit(batch_size)
        .with_for_update(skip_locked=True)
        .all()
    )
    for todo in todos:
        todo.reminder_sent_at = now
    db.flush()
    return todos


def _deliver(db: Session, todo: Todo) -> tuple[int, int]:
    """Return successful and failed destinations for one reminder."""
    user = todo.owner
    successes = failures = 0
    if push_enabled():
        try:
            push = send_to_user(db, user, reminder_payload(todo, user))
            successes += push.delivered
            failures += push.failed
        except Exception as error:  # noqa: BLE001 - the email channel must still run
            logger.warning("Push channel failed (%s)", type(error).__name__)
            failures += 1
    if user.email_reminders:
        try:
            if send_reminder_email(
                user.email,
                todo.title,
                reminder_body(todo, user.language),
                user.language,
            ):
                successes += 1
            else:
                failures += 1
        except Exception as error:  # noqa: BLE001 - one bad row must not stop the batch
            logger.warning("Email channel failed (%s)", type(error).__name__)
            failures += 1
    return successes, failures


def run_once(
    session_factory: sessionmaker,
    now: datetime,
    *,
    batch_size: int = WORKER_BATCH_SIZE,
) -> ReminderRunResult:
    """
    One pass: claim the due reminders, commit the claim, then send them.

    Args:
        session_factory: Opens the pass's own session.
        now: The instant to compare reminders against (aware).
        batch_size: Most rows handled in this pass.

    Returns:
        ReminderRunResult: Rows sent, skipped as stale (overdue by more than
        REMINDER_GRACE) and rows with a failed channel.
    """
    db = session_factory()
    # The rows are used after the claim's commit: keep them loaded.
    db.expire_on_commit = False
    sent = failed = partial = no_channel = 0
    try:
        skipped_stale = skip_stale(db, now)
        todos = claim_due(db, now, batch_size)
        db.commit()
        for todo in todos:
            if now - todo.remind_at > REMINDER_GRACE:
                skipped_stale += 1
            else:
                successes, failures = _deliver(db, todo)
                if successes and failures:
                    partial += 1
                elif failures:
                    failed += 1
                elif successes:
                    sent += 1
                else:
                    no_channel += 1
            _touch_heartbeat()  # a long batch must not look like a hung worker
    finally:
        db.close()
    return ReminderRunResult(
        sent=sent,
        skipped_stale=skipped_stale,
        failed=failed,
        partial=partial,
        no_channel=no_channel,
    )


class StopSignal:
    """
    Set by SIGTERM / SIGINT; `wait` sleeps until then or the timeout.

    A plain flag polled by `wait`, not a `threading.Event`: the signal handler
    runs on the main thread, and a SIGTERM that lands while that thread holds
    the event's lock inside `Event.wait` deadlocks `Event.set`, so the worker
    never stops.
    """

    POLL_SECONDS = 0.2

    def __init__(self) -> None:
        self._set = False

    def set(self, *_args) -> None:
        self._set = True

    def is_set(self) -> bool:
        return self._set

    def wait(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not self._set:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, self.POLL_SECONDS))


def _touch_heartbeat() -> None:
    try:
        HEARTBEAT_PATH.touch()
    except OSError:
        logger.warning("Cannot write the heartbeat file")


def _log_run(result: ReminderRunResult) -> None:
    logger.info(
        "Reminder run: sent=%d skipped_stale=%d failed=%d partial=%d no_channel=%d",
        result.sent,
        result.skipped_stale,
        result.failed,
        result.partial,
        result.no_channel,
    )


def loop(stop: StopSignal, *, enabled: bool = True) -> None:
    """
    Run passes every WORKER_INTERVAL_SECONDS until `stop` is set; a pass that
    claimed a full batch is followed by the next one without waiting.

    Disabled, it only keeps the heartbeat: exiting would make the restart
    policy loop and `docker compose up --wait` (the deploy) fail.
    """
    from config import database

    while not stop.is_set():
        healthy = True
        full_batch = False
        try:
            if enabled:
                result = run_once(database.SessionLocal, datetime.now(UTC))
                _log_run(result)
                full_batch = result.processed >= WORKER_BATCH_SIZE
        except ProgrammingError as error:
            pgcode = getattr(error.orig, "pgcode", None)
            if pgcode in SCHEMA_MISSING_PGCODES:
                # A schema without the reminder columns (the database was rolled
                # back to an older release): wait, don't crash-loop.
                logger.warning("Reminder run skipped, schema not ready (%s)", pgcode)
            else:
                healthy = False
                logger.error("Reminder run failed (ProgrammingError %s)", pgcode)
        except OperationalError as error:
            healthy = False
            logger.warning(
                "Reminder run skipped, database unreachable (%s)", type(error).__name__
            )
        except Exception as error:  # noqa: BLE001 - keep the worker alive
            healthy = False
            logger.error("Reminder run failed (%s)", type(error).__name__)
        if healthy:  # a persistently failing worker goes unhealthy
            _touch_heartbeat()
        if not full_batch:  # a full batch means more may be waiting: go on at once
            stop.wait(WORKER_INTERVAL_SECONDS)


def worker_enabled() -> bool:
    """REMINDER_WORKER_ENABLED, default true."""
    value = os.getenv("REMINDER_WORKER_ENABLED", "true")
    return value.strip().lower() not in ("false", "0", "no", "off")


def main() -> None:
    """Entry point: loop until SIGTERM / SIGINT (finishing the current pass)."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # Handlers first: a SIGTERM right after the first log line must not kill
    # the process with the default action.
    stop = StopSignal()
    signal.signal(signal.SIGTERM, stop.set)
    signal.signal(signal.SIGINT, stop.set)
    enabled = worker_enabled()
    if not enabled:
        logger.info("REMINDER_WORKER_ENABLED is false, no reminders will be sent")
    logger.info("Reminder worker started (every %ds)", WORKER_INTERVAL_SECONDS)
    loop(stop, enabled=enabled)
    logger.info("Reminder worker stopped")


if __name__ == "__main__":
    main()
