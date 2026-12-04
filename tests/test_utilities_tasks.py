"""Tests for Daily TaskManager CRUD, priority, due times, archiving, and privacy/recovery."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from desktop_buddy.utilities import TaskManager, TaskPriority, TaskValidationError


def test_task_crud_priority_due_time_undo_and_archive(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Covers add/edit/delete/complete/undo, duplicate ID protection, archiving, and zero-title logging."""
    current_day = date(2026, 12, 4)
    now_dt = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)

    mgr = TaskManager(
        app_data_dir=tmp_path,
        today_fn=lambda: current_day,
        now_utc_fn=lambda: now_dt,
    )
    completed_signals: list[str] = []
    mgr.task_completed.connect(lambda item: completed_signals.append(item.task_id))

    with caplog.at_level(logging.DEBUG, logger="desktop_buddy.utilities.tasks"):
        with pytest.raises(TaskValidationError):
            mgr.add_task("   ")
        with pytest.raises(TaskValidationError):
            mgr.add_task("Bad due", due_time="99:99")

        t_low = mgr.add_task("  Water plants  ", priority="low")
        t_high = mgr.add_task("Private sensitive budget notes", priority=TaskPriority.HIGH, due_time="17:30")

        # Duplicate explicit ID rejected cleanly.
        with pytest.raises(TaskValidationError, match="Duplicate"):
            mgr.add_task("Other", task_id=t_low.task_id)

        # Pending sorted High -> Normal -> Low.
        pending = mgr.pending_tasks()
        assert [t.task_id for t in pending] == [t_high.task_id, t_low.task_id]

        # Edit updates fields cleanly.
        edited = mgr.edit_task(t_low.task_id, title="Water desk fern", priority="normal", due_time="18:00")
        assert edited.title == "Water desk fern"
        assert edited.priority == TaskPriority.NORMAL
        assert edited.due_time == "18:00"

        # Complete & undo completion preserve count & timestamps cleanly.
        done = mgr.complete_task(t_low.task_id)
        assert done.completed is True
        assert done.completed_at_utc is not None
        assert mgr.daily_completed_count() == 1
        assert completed_signals == [t_low.task_id]

        undone = mgr.uncomplete_task(t_low.task_id)
        assert undone.completed is False
        assert mgr.daily_completed_count() == 0

        # Re-complete then advance day -> archive past completed WITHOUT erasing disk history!
        mgr.complete_task(t_low.task_id)
        current_day = date(2026, 12, 5)
        now_dt = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)
        archived_n = mgr.archive_past_completed()
        assert archived_n == 1
        assert mgr.completed_tasks(include_archived=False) == []
        assert len(mgr.completed_tasks(include_archived=True)) == 1

        # Delete works cleanly.
        assert mgr.delete_task(t_high.task_id) is True
        assert mgr.delete_task("missing") is False

    # Task titles must NEVER appear in logs.
    log_blob = "\n".join(r.message for r in caplog.records)
    assert "Private sensitive budget notes" not in log_blob
    assert "Water desk fern" not in log_blob

    # Reload from disk persists across restarts.
    reloaded = TaskManager(app_data_dir=tmp_path)
    assert len(reloaded.all_tasks()) == 1
    assert reloaded.all_tasks()[0].title == "Water desk fern"


def test_task_manager_recovers_malformed_and_duplicate_disk_json(tmp_path: Path) -> None:
    """Malformed tasks.json or duplicate IDs on disk recover cleanly without crashing."""
    tasks_file = tmp_path / "tasks.json"
    tasks_file.write_text("{corrupt", encoding="utf-8")
    mgr = TaskManager(app_data_dir=tmp_path)
    assert mgr.all_tasks() == []
    assert mgr.last_load_recovered is True

    # Adding after recovery backs up unreadable file and persists cleanly.
    mgr.add_task("Fresh task")
    assert (tmp_path / "tasks.json.corrupt").exists()

    # Duplicate IDs and broken rows in list JSON deduplicate cleanly.
    tasks_file.write_text(
        json.dumps(
            [
                {"task_id": "dup1", "title": "First", "created_at_utc": "2026-12-04T10:00:00+00:00", "created_date": "2026-12-04"},
                {"task_id": "dup1", "title": "Duplicate", "created_at_utc": "2026-12-04T10:01:00+00:00", "created_date": "2026-12-04"},
                "not-a-dict",
            ]
        ),
        encoding="utf-8",
    )
    mgr2 = TaskManager(app_data_dir=tmp_path)
    assert len(mgr2.all_tasks()) == 1
    assert mgr2.all_tasks()[0].title == "First"
