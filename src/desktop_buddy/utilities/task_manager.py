"""Lightweight, privacy-preserving local daily task manager with atomic JSON storage."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from desktop_buddy.utilities.models import (
    TaskItem,
    TaskPriority,
    normalize_hhmm,
    normalize_task_priority,
)
from desktop_buddy.utils.paths import get_app_data_dir

logger = logging.getLogger("desktop_buddy.utilities.tasks")

TASKS_FILENAME = "tasks.json"
MAX_TASK_TITLE_LENGTH = 200
_UNSET = object()


class TaskValidationError(ValueError):
    """Raised when a daily task payload fails validation."""


class TaskManager(QObject):
    """Manages local daily tasks safely without logging private user task content."""

    tasks_changed = Signal()
    task_completed = Signal(object)  # TaskItem

    def __init__(
        self,
        app_data_dir: Path | str | None = None,
        *,
        today_fn: Callable[[], date] | None = None,
        now_utc_fn: Callable[[], datetime] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._app_data_dir = get_app_data_dir(app_data_dir)
        self._tasks_path = self._app_data_dir / TASKS_FILENAME
        self._custom_clocks = today_fn is not None or now_utc_fn is not None
        self._today_fn = today_fn or date.today
        self._now_utc_fn = now_utc_fn or (lambda: datetime.now(timezone.utc))
        self._tasks: dict[str, TaskItem] = {}
        self.last_load_recovered: bool = False
        self.load()

    @property
    def tasks_path(self) -> Path:
        """Return resolved local path to ``tasks.json``."""
        return self._tasks_path

    def load(self) -> list[TaskItem]:
        """Load persisted tasks safely; tolerates missing or corrupt files cleanly."""
        self.last_load_recovered = False
        self._tasks = {}
        if not self._tasks_path.exists():
            return []

        try:
            raw_text = self._tasks_path.read_text(encoding="utf-8")
            payload = json.loads(raw_text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning(
                "Could not parse tasks file at %s (%s); starting with empty view.",
                self._tasks_path,
                type(exc).__name__,
            )
            self.last_load_recovered = True
            return []

        if not isinstance(payload, list):
            logger.warning("Invalid tasks root structure at %s; starting empty.", self._tasks_path)
            self.last_load_recovered = True
            return []

        seen_ids: set[str] = set()
        for entry in payload:
            item = _coerce_task_item(entry)
            if item is None:
                self.last_load_recovered = True
                continue
            if item.task_id in seen_ids:
                self.last_load_recovered = True
                continue
            seen_ids.add(item.task_id)
            self._tasks[item.task_id] = item

        return self.all_tasks()

    def all_tasks(self) -> list[TaskItem]:
        """Return all stored tasks ordered by creation timestamp."""
        return sorted(self._tasks.values(), key=lambda t: t.created_at_utc)

    def pending_tasks(self, *, include_archived: bool = False) -> list[TaskItem]:
        """Return incomplete tasks ordered High -> Normal -> Low priority."""
        priority_rank = {TaskPriority.HIGH: 0, TaskPriority.NORMAL: 1, TaskPriority.LOW: 2}
        items = [
            t
            for t in self._tasks.values()
            if not t.completed and (include_archived or t.archived_date is None)
        ]
        return sorted(items, key=lambda t: (priority_rank.get(t.priority, 1), t.created_at_utc))

    def _task_completed_date_iso(self, task: TaskItem) -> str:
        raw = task.completed_at_utc or ""
        if not raw:
            return task.created_date
        if self._custom_clocks:
            return raw[:10]
        try:
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone().date().isoformat()
        except ValueError:
            return raw[:10] or task.created_date

    def completed_tasks(
        self,
        *,
        for_date: date | None = None,
        include_archived: bool = False,
    ) -> list[TaskItem]:
        """Return completed tasks filtered cleanly by optional date and archive visibility."""
        target_iso = for_date.isoformat() if for_date is not None else None
        items: list[TaskItem] = []
        for task in self._tasks.values():
            if not task.completed:
                continue
            if not include_archived and task.archived_date is not None:
                continue
            if target_iso is not None:
                comp_date = self._task_completed_date_iso(task)
                if comp_date != target_iso:
                    continue
            items.append(task)
        return sorted(items, key=lambda t: t.completed_at_utc or t.created_at_utc, reverse=True)

    def daily_completed_count(self, *, for_date: date | None = None) -> int:
        """Return number of tasks completed on ``for_date`` (defaults to today)."""
        target = for_date or self._today_fn()
        return len(self.completed_tasks(for_date=target, include_archived=True))

    def get_task(self, task_id: str) -> TaskItem | None:
        """Return task matching ``task_id`` or None."""
        return self._tasks.get(task_id)

    def add_task(
        self,
        title: str,
        *,
        priority: TaskPriority | str = TaskPriority.NORMAL,
        due_time: str | None = None,
        task_id: str | None = None,
    ) -> TaskItem:
        """Validate, create, and persist a new daily task."""
        clean_title = _validate_title(title)
        resolved_due = _validate_due_time(due_time)
        resolved_priority = normalize_task_priority(priority)

        if task_id is not None:
            clean_id = str(task_id).strip()
            if not clean_id:
                raise TaskValidationError("Task ID cannot be empty.")
            if clean_id in self._tasks:
                raise TaskValidationError(f"Duplicate task ID: {clean_id}")
            resolved_id = clean_id
        else:
            resolved_id = uuid.uuid4().hex[:12]
            while resolved_id in self._tasks:
                resolved_id = uuid.uuid4().hex[:12]

        now_utc = self._now_utc_fn()
        today = self._today_fn()
        item = TaskItem(
            task_id=resolved_id,
            title=clean_title,
            created_at_utc=now_utc.isoformat(),
            created_date=today.isoformat(),
            due_time=resolved_due,
            completed=False,
            completed_at_utc=None,
            priority=resolved_priority,
            archived_date=None,
        )
        self._tasks[item.task_id] = item
        self._persist()
        self.tasks_changed.emit()
        return item

    def edit_task(
        self,
        task_id: str,
        *,
        title: Any = _UNSET,
        priority: Any = _UNSET,
        due_time: Any = _UNSET,
    ) -> TaskItem:
        """Update an existing task's title, priority, or due time safely."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise TaskValidationError("Task not found.")

        new_title = existing.title if title is _UNSET else _validate_title(title)
        new_priority = (
            existing.priority if priority is _UNSET else normalize_task_priority(priority)
        )
        new_due = existing.due_time if due_time is _UNSET else _validate_due_time(due_time)

        updated = TaskItem(
            task_id=existing.task_id,
            title=new_title,
            created_at_utc=existing.created_at_utc,
            created_date=existing.created_date,
            due_time=new_due,
            completed=existing.completed,
            completed_at_utc=existing.completed_at_utc,
            priority=new_priority,
            archived_date=existing.archived_date,
        )
        self._tasks[task_id] = updated
        self._persist()
        self.tasks_changed.emit()
        return updated

    def delete_task(self, task_id: str) -> bool:
        """Delete a task permanently from local storage cleanly."""
        if task_id not in self._tasks:
            return False
        del self._tasks[task_id]
        self._persist()
        self.tasks_changed.emit()
        return True

    def complete_task(self, task_id: str) -> TaskItem:
        """Mark a pending task complete with completion timestamp and celebrate signal."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise TaskValidationError("Task not found.")
        if existing.completed:
            return existing

        updated = TaskItem(
            task_id=existing.task_id,
            title=existing.title,
            created_at_utc=existing.created_at_utc,
            created_date=existing.created_date,
            due_time=existing.due_time,
            completed=True,
            completed_at_utc=self._now_utc_fn().isoformat(),
            priority=existing.priority,
            archived_date=existing.archived_date,
        )
        self._tasks[task_id] = updated
        self._persist()
        self.tasks_changed.emit()
        self.task_completed.emit(updated)
        return updated

    def uncomplete_task(self, task_id: str) -> TaskItem:
        """Undo task completion cleanly without deleting history."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise TaskValidationError("Task not found.")
        if not existing.completed:
            return existing

        updated = TaskItem(
            task_id=existing.task_id,
            title=existing.title,
            created_at_utc=existing.created_at_utc,
            created_date=existing.created_date,
            due_time=existing.due_time,
            completed=False,
            completed_at_utc=None,
            priority=existing.priority,
            archived_date=None,
        )
        self._tasks[task_id] = updated
        self._persist()
        self.tasks_changed.emit()
        return updated

    def toggle_task(self, task_id: str) -> TaskItem:
        """Toggle task completion state cleanly."""
        existing = self._tasks.get(task_id)
        if existing is None:
            raise TaskValidationError("Task not found.")
        if existing.completed:
            return self.uncomplete_task(task_id)
        return self.complete_task(task_id)

    def archive_past_completed(self, *, current_date: date | None = None) -> int:
        """Move completed tasks from previous days out of today's active checklist without deleting them."""
        today_iso = (current_date or self._today_fn()).isoformat()
        archived_count = 0
        for tid, task in list(self._tasks.items()):
            if not task.completed or task.archived_date is not None:
                continue
            comp_day = self._task_completed_date_iso(task)
            if comp_day < today_iso:
                self._tasks[tid] = TaskItem(
                    task_id=task.task_id,
                    title=task.title,
                    created_at_utc=task.created_at_utc,
                    created_date=task.created_date,
                    due_time=task.due_time,
                    completed=task.completed,
                    completed_at_utc=task.completed_at_utc,
                    priority=task.priority,
                    archived_date=today_iso,
                )
                archived_count += 1
        if archived_count:
            self._persist()
            self.tasks_changed.emit()
        return archived_count

    def _persist(self) -> None:
        self._tasks_path.parent.mkdir(parents=True, exist_ok=True)
        if self._tasks_path.exists() and self.last_load_recovered:
            backup = self._tasks_path.with_suffix(".json.corrupt")
            try:
                os.replace(self._tasks_path, backup)
            except OSError:
                pass
            self.last_load_recovered = False

        serialized_items: list[dict[str, Any]] = []
        for task in self.all_tasks():
            row = asdict(task)
            row["priority"] = task.priority.value
            serialized_items.append(row)

        payload = json.dumps(serialized_items, indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self._tasks_path.parent),
            prefix=f".{TASKS_FILENAME}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self._tasks_path)
            logger.debug("Saved %d local task record(s).", len(serialized_items))
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def _validate_title(raw_title: Any) -> str:
    if not isinstance(raw_title, str):
        raise TaskValidationError("Task title must be text.")
    cleaned = " ".join(raw_title.strip().split())
    if not cleaned:
        raise TaskValidationError("Please enter a task title.")
    if len(cleaned) > MAX_TASK_TITLE_LENGTH:
        raise TaskValidationError(
            f"Task title must be at most {MAX_TASK_TITLE_LENGTH} characters."
        )
    return cleaned


def _validate_due_time(raw_due: Any) -> str | None:
    if raw_due is None:
        return None
    cleaned = str(raw_due).strip()
    if not cleaned:
        return None
    normalized = normalize_hhmm(cleaned, default=None)
    if normalized is None:
        raise TaskValidationError("Due time must use HH:MM (24-hour) format.")
    return normalized


def _coerce_task_item(raw: Any) -> TaskItem | None:
    if not isinstance(raw, dict):
        return None
    task_id = raw.get("task_id")
    title = raw.get("title")
    created_at = raw.get("created_at_utc")
    created_date = raw.get("created_date")
    if not all(isinstance(v, str) and v.strip() for v in (task_id, title, created_at, created_date)):
        return None
    clean_title = " ".join(title.strip().split())[:MAX_TASK_TITLE_LENGTH]
    if not clean_title:
        return None
    due = normalize_hhmm(raw.get("due_time"), default=None)
    completed = bool(raw.get("completed", False))
    comp_at = raw.get("completed_at_utc")
    if not isinstance(comp_at, str) or not comp_at.strip():
        comp_at = None
    archived = raw.get("archived_date")
    if not isinstance(archived, str) or not archived.strip():
        archived = None
    return TaskItem(
        task_id=task_id.strip(),
        title=clean_title,
        created_at_utc=created_at.strip(),
        created_date=created_date.strip(),
        due_time=due,
        completed=completed,
        completed_at_utc=comp_at,
        priority=normalize_task_priority(raw.get("priority")),
        archived_date=archived,
    )
