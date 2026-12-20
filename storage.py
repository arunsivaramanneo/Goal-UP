"""Data persistence module for Goal UP To Do List application."""

import json
import os
import uuid
from datetime import date, datetime
from pathlib import Path


def get_data_path() -> Path:
    """Get the path to the tasks JSON file."""
    data_dir = Path.home() / ".local" / "share" / "goal-up"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "tasks.json"


def get_settings_path() -> Path:
    """Get the path to the settings JSON file."""
    data_dir = Path.home() / ".local" / "share" / "goal-up"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "settings.json"


def load_settings() -> dict:
    """Load settings from the JSON file."""
    path = get_settings_path()
    default_settings = {"theme": "system"}
    
    if not path.exists():
        return default_settings
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            settings = json.load(f)
            # Ensure default theme if missing
            if "theme" not in settings:
                settings["theme"] = "system"
            return settings
    except (json.JSONDecodeError, IOError):
        return default_settings


def save_settings(settings: dict) -> None:
    """Save settings to the JSON file."""
    path = get_settings_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except IOError:
        pass


def _infer_goal_year(goal: dict, fallback_year: int) -> int:
    """Determine a goal's target year, falling back to created_at or fallback_year."""
    raw_year = goal.get("target_year")
    if raw_year is not None:
        try:
            return int(raw_year)
        except (TypeError, ValueError):
            pass

    created_at = goal.get("created_at", "")
    if created_at:
        try:
            return datetime.fromisoformat(str(created_at).replace("Z", "+00:00")).year
        except (TypeError, ValueError):
            pass

    return fallback_year


def _filter_tasks_preserving_hierarchy(tasks: list[dict], keep_completed: bool) -> list[dict]:
    """Return copies of tasks matching keep_completed, clearing orphaned parent links."""
    filtered = [dict(t) for t in tasks if bool(t.get("completed", False)) is keep_completed]
    valid_ids = {t.get("id") for t in filtered if t.get("id")}
    for t in filtered:
        p_id = t.get("parent_id", "")
        if p_id and p_id not in valid_ids:
            t["parent_id"] = ""
            t["depth"] = 0
    return filtered


def split_goal_for_next_year(
    goal: dict, target_year: int, source_year: int | None = None
) -> tuple[dict, dict]:
    """Split an incomplete goal when moving it to target_year.

    Keeps the original goal with its closed (completed) tasks in source_year marked
    with ``moved_to_year = target_year``, and returns a new goal for target_year
    containing only pending/active tasks and ``rolled_over_from = source_year``.
    """
    src_year = source_year if source_year is not None else _infer_goal_year(goal, target_year - 1)
    tasks = goal.get("tasks", [])

    closed_tasks = _filter_tasks_preserving_hierarchy(tasks, keep_completed=True)
    pending_tasks = _filter_tasks_preserving_hierarchy(tasks, keep_completed=False)

    kept_goal = dict(goal)
    kept_goal["target_year"] = src_year
    kept_goal["tasks"] = closed_tasks
    kept_goal["moved_to_year"] = target_year

    next_goal = dict(goal)
    next_goal["id"] = uuid.uuid4().hex
    next_goal["target_year"] = target_year
    next_goal["completed"] = False
    next_goal["completion_date"] = ""
    next_goal["tasks"] = pending_tasks
    next_goal.pop("moved_to_year", None)
    next_goal["rolled_over_from"] = goal.get("rolled_over_from") or src_year

    return kept_goal, next_goal


def rollover_incomplete_goals(goals: list[dict], target_year: int | None = None) -> tuple[list[dict], int]:
    """Carry over incomplete goals and pending tasks from earlier years to target_year.

    The original goal and its closed tasks remain in the source year marked with
    ``moved_to_year``, while a new goal with only pending/active tasks is created
    for ``target_year``.

    Returns (updated_goals, rolled_over_count).
    """
    target_year = target_year or date.today().year
    rolled_count = 0
    updated_goals: list[dict] = []

    for goal in goals:
        if goal.get("completed", False) or goal.get("moved_to_year"):
            updated_goals.append(goal)
            continue

        goal_year = _infer_goal_year(goal, target_year)
        if goal_year < target_year:
            kept_goal, next_goal = split_goal_for_next_year(goal, target_year, source_year=goal_year)
            updated_goals.append(kept_goal)
            updated_goals.append(next_goal)
            rolled_count += 1
        else:
            updated_goals.append(goal)

    return updated_goals, rolled_count


def load_tasks() -> list[dict]:
    """Load tasks from the JSON file."""
    path = get_data_path()
    if not path.exists():
        return []
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def save_tasks(tasks: list[dict]) -> None:
    """Save tasks to the JSON file."""
    path = get_data_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(tasks, f, indent=2, ensure_ascii=False)


def export_to_ics(tasks: list[dict], output_path: str) -> bool:
    """Export goals and tasks to an ICS file."""
    import uuid
    from datetime import datetime, timezone
    
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Goal UP//NONSGML v1.0//EN"
    ]
    
    now_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    
    for goal in tasks:
        if goal.get("end_date"):
            try:
                dt = datetime.strptime(goal["end_date"], "%Y-%m-%d")
                date_str = dt.strftime("%Y%m%d")
                
                lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:{uuid.uuid4()}",
                    f"DTSTAMP:{now_str}",
                    f"DTSTART;VALUE=DATE:{date_str}",
                    f"SUMMARY:Goal: {goal['title']}",
                    f"DESCRIPTION:{goal.get('description', '')}",
                    "END:VEVENT"
                ])
            except ValueError:
                pass
        
        for task in goal.get("tasks", []):
            if task.get("end_date"):
                try:
                    dt = datetime.strptime(task["end_date"], "%Y-%m-%d")
                    date_str = dt.strftime("%Y%m%d")
                    
                    lines.extend([
                        "BEGIN:VEVENT",
                        f"UID:{uuid.uuid4()}",
                        f"DTSTAMP:{now_str}",
                        f"DTSTART;VALUE=DATE:{date_str}",
                        f"SUMMARY:Task: {task['text']} (Goal: {goal['title']})",
                        "END:VEVENT"
                    ])
                except ValueError:
                    pass
    
    lines.append("END:VCALENDAR")
    
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return True
    except IOError:
        return False


def export_backup(tasks: list[dict], output_path: str) -> bool:
    """Export goals and tasks to a JSON file for backup."""
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(tasks, f, indent=2, ensure_ascii=False)
        return True
    except IOError:
        return False


def import_backup(input_path: str) -> list[dict] | None:
    """Import goals and tasks from a JSON backup file."""
    try:
        with open(input_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None
