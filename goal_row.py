"""Goal row widget with expandable tasks."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Gdk, GObject, GLib
import cairo

import uuid
from edit_dialog import EditTaskDialog
from datetime import datetime, date, timedelta


def _format_num(val: float) -> str:
    """Format a float cleanly as an integer when it has no fractional part."""
    return str(int(val)) if float(val).is_integer() else f"{val:.1f}"


def _build_reschedule_button(on_pick_date) -> Gtk.MenuButton:
    """Build a compact MenuButton with Today / Tomorrow / Next Week presets."""
    btn = Gtk.MenuButton()
    btn.set_icon_name("x-office-calendar-symbolic")
    btn.set_tooltip_text("Reschedule overdue item")
    btn.set_valign(Gtk.Align.CENTER)
    btn.add_css_class("flat")
    btn.add_css_class("circular")
    btn.add_css_class("warning")

    popover = Gtk.Popover()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_margin_top(6)
    box.set_margin_bottom(6)
    box.set_margin_start(6)
    box.set_margin_end(6)

    hdr = Gtk.Label(label="Reschedule to:")
    hdr.add_css_class("caption")
    hdr.add_css_class("dim-label")
    hdr.set_halign(Gtk.Align.START)
    hdr.set_margin_start(4)
    box.append(hdr)

    for label, days_offset in [("Today", 0), ("Tomorrow", 1), ("Next Week (+7d)", 7)]:
        item_btn = Gtk.Button(label=label)
        item_btn.add_css_class("flat")
        item_btn.set_halign(Gtk.Align.FILL)
        def _clicked(_b, offset=days_offset, pop=popover):
            pop.popdown()
            on_pick_date((date.today() + timedelta(days=offset)).isoformat())
        item_btn.connect("clicked", _clicked)
        box.append(item_btn)

    popover.set_child(box)
    btn.set_popover(popover)
    btn.set_visible(False)
    return btn


class SubTaskRow(Adw.ActionRow):
    """A row widget representing a sub-task within a goal."""

    __gtype_name__ = "SubTaskRow"

    __gsignals__ = {
        "task-toggled": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        "task-deleted": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "task-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "reminder-set": (GObject.SignalFlags.RUN_FIRST, None, (str,)), # date string
    }

    def __init__(self, text: str, completed: bool = False, end_date: str = "", id: str = None, parent_id: str = "", depth: int = 0, end_time: str = "", recurrence: str = "none", recurrence_days: str = "", created_at: str = None):
        super().__init__()

        self._id = id or uuid.uuid4().hex
        self._parent_id = parent_id
        self._depth = depth
        self._text = text
        self._completed = completed
        self._created_at = created_at or datetime.now().isoformat()
        self._end_date = end_date
        self._end_time = end_time
        self._completion_date = ""  # Initialized later if provided
        self._recurrence = recurrence or "none"
        self._recurrence_days = recurrence_days or ""

        self.set_title(GLib.markup_escape_text(text))
        self.set_margin_start(self._depth * 24)

        # Checkbox
        self.check_button = Gtk.CheckButton()
        self.check_button.set_active(completed)
        self.check_button.set_valign(Gtk.Align.CENTER)
        self.check_button.connect("toggled", self._on_check_toggled)
        self.add_prefix(self.check_button)

        # Days remaining label (only shown if end_date is set)
        self.remaining_label = Gtk.Label(label="")
        self.remaining_label.set_valign(Gtk.Align.CENTER)
        self.remaining_label.add_css_class("dim-label")
        self.remaining_label.set_margin_end(8)
        self.add_suffix(self.remaining_label)
        self._update_days_remaining()

        # Action buttons box
        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.add_suffix(actions_box)

        # Quick reschedule button (visible when overdue)
        self.reschedule_button = _build_reschedule_button(self._on_quick_reschedule)
        actions_box.append(self.reschedule_button)
        self._update_days_remaining()

        # Edit button
        edit_button = Gtk.Button()
        edit_button.set_icon_name("document-edit-symbolic")
        edit_button.set_valign(Gtk.Align.CENTER)
        edit_button.add_css_class("flat")
        edit_button.add_css_class("circular")
        edit_button.connect("clicked", self._on_edit_clicked)
        actions_box.append(edit_button)

        # Delete button
        delete_button = Gtk.Button()
        delete_button.set_icon_name("user-trash-symbolic")
        delete_button.set_valign(Gtk.Align.CENTER)
        delete_button.add_css_class("flat")
        delete_button.add_css_class("circular")
        delete_button.connect("clicked", self._on_delete_clicked)
        actions_box.append(delete_button)

        self._update_style()

    @property
    def task_text(self) -> str:
        return self._text

    @property
    def completed(self) -> bool:
        return self._completed

    @property
    def end_date(self) -> str:
        return self._end_date

    @property
    def end_time(self) -> str:
        return self._end_time

    @property
    def id(self) -> str:
        return self._id

    @property
    def parent_id(self) -> str:
        return self._parent_id

    @property
    def created_at(self) -> str:
        return self._created_at

    @parent_id.setter
    def parent_id(self, value: str) -> None:
        self._parent_id = value

    @property
    def recurrence(self) -> str:
        return self._recurrence

    @property
    def recurrence_days(self) -> str:
        return self._recurrence_days

    @property
    def depth(self) -> int:
        return self._depth

    @depth.setter
    def depth(self, value: int) -> None:
        self._depth = value
        self.set_margin_start(value * 24)

    def _on_quick_reschedule(self, new_date_str: str) -> None:
        """Reschedule this task to a new date."""
        self._end_date = new_date_str
        self._update_days_remaining()
        self.emit("task-changed", self._text)
        parent_goal = self._get_parent_goal()
        if parent_goal:
            parent_goal.reorder_tasks()

    def _on_check_toggled(self, button: Gtk.CheckButton) -> None:
        self._completed = button.get_active()
        if self._completed:
            self._completion_date = date.today().isoformat()
        else:
            self._completion_date = ""
        self._update_days_remaining()
        self._update_style()
        self.emit("task-toggled", self._completed)

    def _on_delete_clicked(self, button: Gtk.Button) -> None:
        """Delete task immediately (recoverable via Undo toast in MainWindow)."""
        self.emit("task-deleted")

    def _on_edit_clicked(self, button: Gtk.Button) -> None:
        # Get list of possible parents (all OTHER tasks in this goal to avoid cycles for now)
        # This is simplified; window.py will handle complex cycle detection if needed
        # For now, just allow selecting any task that isn't this one or a descendant.
        possible_parents = []
        parent_goal = self._get_parent_goal()
        if parent_goal:
            all_tasks = parent_goal.get_tasks_with_ids()
            # Filter out self and potential descendants to avoid cycles
            descendants = self._get_descendant_ids(all_tasks)
            for t_id, t_text in all_tasks:
                if t_id != self._id and t_id not in descendants:
                    possible_parents.append((t_id, t_text))

        dialog = EditTaskDialog(self._text, self._end_date, self._parent_id, possible_parents, self._end_time, self._completion_date, self._recurrence, self._recurrence_days)
        dialog.connect("save", self._on_edit_save)
        # Find the root window to present the dialog
        root = self.get_root()
        if root:
            dialog.present(root)

    def _get_parent_goal(self):
        """Find the GoalRow containing this subtask."""
        widget = self.get_parent()
        while widget and not isinstance(widget, GoalRow):
            widget = widget.get_parent()
        return widget

    def _get_descendant_ids(self, all_tasks_data):
        """Find all recursive descendant IDs of this task."""
        # all_tasks_data is list of (id, text, parent_id)
        # Wait, get_tasks_with_ids needs to return parent_id too
        descendants = set()
        to_check = [self._id]
        
        # Need a more complete list for this
        parent_goal = self._get_parent_goal()
        if not parent_goal:
            return descendants
            
        full_tasks = parent_goal.get_tasks_full()
        
        while to_check:
            current_id = to_check.pop()
            for t in full_tasks:
                if t.get("parent_id") == current_id:
                    if t["id"] not in descendants:
                        descendants.add(t["id"])
                        to_check.append(t["id"])
        return descendants

    def _on_edit_save(self, dialog: EditTaskDialog, text: str, end_date: str, parent_id: str, end_time: str, completion_date: str, recurrence: str, recurrence_days: str) -> None:
        self._text = text
        self._end_date = end_date
        self._end_time = end_time
        self._parent_id = parent_id
        self._completion_date = completion_date
        self._recurrence = recurrence or "none"
        self._recurrence_days = recurrence_days or ""
        if self._completion_date and not self._completed:
            # If user manually sets a completion date, mark as completed
            self.check_button.set_active(True)
            self._completed = True
        elif not self._completion_date and self._completed:
             # If user clears completion date, mark as incomplete
             self.check_button.set_active(False)
             self._completed = False
        self._update_days_remaining()
        self._update_style()
        
        # Check if reminder was just set or updated
        if self._recurrence != "none" and self._end_date:
            self.emit("reminder-set", self._end_date)
            
        self.emit("task-changed", self._text)
        # Re-trigger reordering in parent goal
        parent_goal = self._get_parent_goal()
        if parent_goal:
            parent_goal.reorder_tasks()

    def _update_style(self) -> None:
        recur_sym = " 🔄" if self._recurrence != "none" else ""
        escaped_text = GLib.markup_escape_text(self._text)
        if self._completed:
            self.add_css_class("dim-label")
            self.set_title(f"<s>{escaped_text}{recur_sym}</s>")
            self.set_use_markup(True)
        else:
            self.remove_css_class("dim-label")
            self.set_title(f"{escaped_text}{recur_sym}")
            self.set_use_markup(True)

    def _update_days_remaining(self) -> None:
        """Update the days remaining label based on end date and completion status."""
        if not self._end_date and not self._completed:
            self.remaining_label.set_label("")
            if hasattr(self, "reschedule_button"):
                self.reschedule_button.set_visible(False)
            return

        if not self._end_date:
            self.remaining_label.set_label("")
            if hasattr(self, "reschedule_button"):
                self.reschedule_button.set_visible(False)
            return

        is_overdue = False
        try:
            end_date = datetime.strptime(self._end_date, "%Y-%m-%d").date()
            today = date.today()
            days = (end_date - today).days
            
            if days < 0:
                self.remaining_label.set_label(f"Overdue by {abs(days)}d")
                self.remaining_label.add_css_class("error")
                is_overdue = not self._completed
            else:
                self.remaining_label.set_label(f"{days}d left")
                self.remaining_label.remove_css_class("error")
                
        except (ValueError, TypeError):
            self.remaining_label.set_label("")
            
        # Update completion info if completed
        if self._completed:
            if self._completion_date:
                self.remaining_label.set_label(f"Completed on {self._completion_date}")
            else:
                self.remaining_label.set_label("Completed")
            self.remaining_label.remove_css_class("error")
            is_overdue = False

        if hasattr(self, "reschedule_button"):
            self.reschedule_button.set_visible(is_overdue)


class GoalRow(Adw.ExpanderRow):
    """An expandable row widget representing a goal with sub-tasks."""

    __gtype_name__ = "GoalRow"

    __gsignals__ = {
        "goal-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "goal-deleted": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "edit-requested": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "reminder-set": (GObject.SignalFlags.RUN_FIRST, None, (str, str)), # task_text, date
        "subtask-deleted": (GObject.SignalFlags.RUN_FIRST, None, (object,)), # deleted task dict
    }

    def __init__(self, title: str, description: str = "", completed: bool = False, tasks: list = None, created_at: str = None, end_date: str = "", id: str = None, parent_id: str = "", depth: int = 0, color: str = None, end_time: str = "", recurrence: str = "none", recurrence_days: str = "", goal_type: str = "checklist", current_value: float = 0.0, target_value: float = 10.0, unit: str = "", target_year: int = None, rolled_over_from: int = None, priority: str = "medium", category: str = "", notes: list = None):
        super().__init__()

        self._id = id or uuid.uuid4().hex
        self._parent_id = parent_id
        self._depth = depth
        self._title = title
        self._description = description
        self._completed = completed
        self._tasks = tasks or []
        self._subtask_rows = []  # Track sub-task rows for persistence
        self._created_at = created_at or datetime.now().isoformat()
        self._end_date = end_date or ""
        self._end_time = end_time or ""
        self._completion_date = ""  # Initialized later if provided
        self._color = color or "rgb(53,132,228)" # Default blue
        self._recurrence = recurrence or "none"
        self._recurrence_days = recurrence_days or ""
        self._goal_type = goal_type or "checklist"
        self._current_value = float(current_value or 0.0)
        self._target_value = max(1.0, float(target_value or 10.0))
        self._unit = unit or ""
        self._target_year = int(target_year) if target_year else date.today().year
        self._rolled_over_from = int(rolled_over_from) if rolled_over_from else None
        self._priority = priority if priority in ("high", "medium", "low") else "medium"
        self._category = (category or "").strip()
        self._notes = [dict(n) for n in (notes or [])]

        self.set_title(GLib.markup_escape_text(title))
        self.set_margin_start(self._depth * 24)

        # Color indicator
        self.color_indicator = Gtk.Image.new_from_icon_name("media-record-symbolic")
        self.color_indicator.set_valign(Gtk.Align.CENTER)
        
        # We need to parse color string to Gdk.RGBA to set it
        rgba = Gdk.RGBA()
        if rgba.parse(self._color):
            # Create a snapshot to draw the colored circle? 
            # Or just use CSS. But CSS is hard with dynamic colors.
            # Best is to use custom drawing or a snapshot. 
            # Actually Gtk.Image doesn't easily support arbitrary colors without CSS provider.
            # Let's try drawing a crude circle with Gtk.DrawingArea? Too heavy.
            # Let's use CSS provider with a unique class name? Maybe too many classes.
            # Let's use a Gtk.Box with a background color using CSS (but inline style is not supported directly in Gtk4 without parsing).
            # Actually, we can use Gtk.Widget.set_cursor or something? No.
            
            # Use a simple helper to apply color to the icon?
            # In Gtk4, we can use a custom paintable?
            # Or simpler: Just use a label with a colored unicode circle? 🔴 🟠 🟡 🟢 🔵 🟣 🟤 ⚫ ⚪
            # But user can pick ANY color.
            
            # Let's try inserting a small DrawingArea.
            self.color_indicator = Gtk.DrawingArea()
            self.color_indicator.set_content_width(12)
            self.color_indicator.set_content_height(12)
            self.color_indicator.set_valign(Gtk.Align.CENTER)
            self.color_indicator.set_draw_func(self._draw_color_indicator)
            
        self.add_prefix(self.color_indicator)

        # Checkbox for goal completion
        self.check_button = Gtk.CheckButton()
        self.check_button.set_active(completed)
        self.check_button.set_valign(Gtk.Align.CENTER)
        self.check_button.connect("toggled", self._on_check_toggled)
        self.add_prefix(self.check_button)

        # Percentage completion label
        self.progress_label = Gtk.Label(label="0%")
        self.count_label = Gtk.Label(label="0/0")
        self.days_label = Gtk.Label(label="0d")
        self.remaining_label = Gtk.Label(label="")

        self._update_days_elapsed()
        self._update_days_remaining()
        self._update_subtitle()

        # Add task entry row (at the top)
        self._add_task_row = Adw.ActionRow()
        self._add_task_row.set_title("Add Task")
        self._add_task_row.add_css_class("dim-label")
        
        add_icon = Gtk.Image.new_from_icon_name("list-add-symbolic")
        add_icon.set_valign(Gtk.Align.CENTER)
        self._add_task_row.add_prefix(add_icon)

        self.task_entry = Gtk.Entry()
        self.task_entry.set_placeholder_text("New task...")
        self.task_entry.set_valign(Gtk.Align.CENTER)
        self.task_entry.set_hexpand(True)
        self.task_entry.connect("activate", self._on_add_task)
        self._add_task_row.add_suffix(self.task_entry)

        add_button = Gtk.Button()
        add_button.set_icon_name("list-add-symbolic")
        add_button.set_valign(Gtk.Align.CENTER)
        add_button.add_css_class("flat")
        add_button.connect("clicked", self._on_add_task)
        self._add_task_row.add_suffix(add_button)

        # Add the "Add Task" row first (at the top)
        self.add_row(self._add_task_row)

        # Load existing tasks (they will appear below the Add Task row)
        if tasks:
            # We'll re-add them in window/_load_goals or use a helper
            # But here we need to handle the structure.
            # For now, just add them as flat, window.py will handle the full hierarchy.
            for task in tasks:
                self._add_subtask_from_dict(task)

        self._extend_end_date_to_tasks()
        self.reorder_tasks()

        self._update_style()
        self._update_progress()

        # Action buttons box at the very end
        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.add_suffix(actions_box)

        # Priority badge (shown for High / Low priority)
        self.priority_badge = Gtk.Label(label="")
        self.priority_badge.add_css_class("caption")
        self.priority_badge.set_valign(Gtk.Align.CENTER)
        self.priority_badge.set_margin_end(6)
        actions_box.append(self.priority_badge)

        # Nudge badge (Needs Breakdown / Stalled)
        self.nudge_label = Gtk.Label(label="")
        self.nudge_label.add_css_class("caption")
        self.nudge_label.add_css_class("warning")
        self.nudge_label.set_valign(Gtk.Align.CENTER)
        self.nudge_label.set_margin_end(6)
        self.nudge_label.set_visible(False)
        actions_box.append(self.nudge_label)

        # Numeric quick -1 / +1 buttons (only visible for numeric goals)
        self.dec_button = Gtk.Button(label="-1")
        self.dec_button.set_valign(Gtk.Align.CENTER)
        self.dec_button.add_css_class("flat")
        self.dec_button.add_css_class("circular")
        self.dec_button.set_tooltip_text("Decrease progress by 1")
        self.dec_button.connect("clicked", lambda _b: self._adjust_numeric(-1))
        actions_box.append(self.dec_button)

        self.inc_button = Gtk.Button(label="+1")
        self.inc_button.set_valign(Gtk.Align.CENTER)
        self.inc_button.add_css_class("flat")
        self.inc_button.add_css_class("circular")
        self.inc_button.add_css_class("accent")
        self.inc_button.set_tooltip_text("Increase progress by 1")
        self.inc_button.connect("clicked", lambda _b: self._adjust_numeric(1))
        actions_box.append(self.inc_button)

        # Quick reschedule button (visible when overdue)
        self.reschedule_button = _build_reschedule_button(self._on_quick_reschedule)
        actions_box.append(self.reschedule_button)

        # Edit button
        edit_button = Gtk.Button()
        edit_button.set_icon_name("document-edit-symbolic")
        edit_button.set_valign(Gtk.Align.CENTER)
        edit_button.add_css_class("flat")
        edit_button.add_css_class("circular")
        edit_button.connect("clicked", self._on_edit_clicked)
        actions_box.append(edit_button)

        # Delete button
        delete_button = Gtk.Button()
        delete_button.set_icon_name("user-trash-symbolic")
        delete_button.set_valign(Gtk.Align.CENTER)
        delete_button.add_css_class("flat")
        delete_button.add_css_class("circular")
        delete_button.connect("clicked", self._on_delete_clicked)
        actions_box.append(delete_button)

        self._sync_numeric_controls()
        self._update_priority_badge()
        self._update_days_remaining()
        self._update_progress()
        self._update_nudge_badge()

    @property
    def goal_title(self) -> str:
        return self._title

    @property
    def description(self) -> str:
        return self._description

    @property
    def completed(self) -> bool:
        return self._completed

    @property
    def created_at(self) -> str:
        return self._created_at

    @property
    def end_date(self) -> str:
        return self._end_date

    @property
    def end_time(self) -> str:
        return self._end_time

    @property
    def id(self) -> str:
        return self._id

    @property
    def parent_id(self) -> str:
        return self._parent_id

    @parent_id.setter
    def parent_id(self, value: str) -> None:
        self._parent_id = value

    @property
    def depth(self) -> int:
        return self._depth

    @depth.setter
    def depth(self, value: int) -> None:
        self._depth = value
        self.set_margin_start(value * 24)

    @property
    def recurrence(self) -> str:
        return self._recurrence

    @property
    def recurrence_days(self) -> str:
        return self._recurrence_days

    @property
    def goal_type(self) -> str:
        return self._goal_type

    @property
    def current_value(self) -> float:
        return self._current_value

    @property
    def target_value(self) -> float:
        return self._target_value

    @property
    def unit(self) -> str:
        return self._unit

    @property
    def target_year(self) -> int:
        return self._target_year

    @property
    def rolled_over_from(self) -> int | None:
        return self._rolled_over_from

    @property
    def priority(self) -> str:
        return self._priority

    @property
    def category(self) -> str:
        return self._category

    @property
    def notes(self) -> list[dict]:
        return [dict(n) for n in self._notes]

    def restore_subtask(self, task_dict: dict) -> SubTaskRow:
        """Restore a previously deleted sub-task from its dictionary snapshot."""
        row = self._add_subtask_from_dict(task_dict)
        self.reorder_tasks()
        self._update_progress()
        self._update_nudge_badge()
        self.emit("goal-changed")
        return row

    def get_tasks(self) -> list:
        """Get all sub-tasks as list of dicts."""
        tasks = []
        for row in self._subtask_rows:
            tasks.append({
                "id": row.id,
                "parent_id": row.parent_id,
                "text": row.task_text,
                "completed": row.completed,
                "end_date": row.end_date,
                "end_time": row.end_time,
                "completion_date": getattr(row, "_completion_date", ""),
                "created_at": row.created_at,
                "recurrence": row.recurrence,
                "recurrence_days": row.recurrence_days
            })
        return tasks

    def get_tasks_full(self) -> list:
        """Alias for get_tasks() used for internal logic."""
        return self.get_tasks()

    def get_tasks_with_ids(self) -> list[tuple[str, str]]:
        """Return list of (id, text) for possible parents."""
        return [(row.id, row.task_text) for row in self._subtask_rows]

    @property
    def color(self) -> str:
        return self._color

    def update_details(self, title: str, description: str, end_date: str = "", parent_id: str = "", color: str = None, end_time: str = "", completion_date: str = "", goal_type: str = "checklist", current_value: float = 0.0, target_value: float = 10.0, unit: str = "", target_year: int = None, priority: str = None, category: str = None, notes: list = None) -> None:
        """Update goal details including completion date, numeric target, year, priority, category, and notes."""
        self._title = title
        self._description = description
        self._end_date = end_date
        self._end_time = end_time
        self._parent_id = parent_id
        self._completion_date = completion_date
        self._goal_type = goal_type or "checklist"
        self._current_value = float(current_value or 0.0)
        self._target_value = max(1.0, float(target_value or 10.0))
        self._unit = unit or ""
        if priority is not None and priority in ("high", "medium", "low"):
            self._priority = priority
        if category is not None:
            self._category = category.strip()
        if notes is not None:
            self._notes = [dict(n) for n in notes]
        if target_year is not None:
            self._target_year = int(target_year)
            if self._rolled_over_from and self._rolled_over_from >= self._target_year:
                self._rolled_over_from = None
        self._extend_end_date_to_tasks()
        
        if self._completion_date and not self._completed:
            self.check_button.set_active(True)
            self._completed = True
        elif not self._completion_date and self._completed:
            self.check_button.set_active(False)
            self._completed = False

        if color:
            self._color = color
            self.color_indicator.queue_draw()
            
        self.set_title(GLib.markup_escape_text(title))
        self._sync_numeric_controls()
        self._update_priority_badge()
        self._update_days_remaining()
        self._update_progress()
        self._update_nudge_badge()
        self._update_subtitle()
        self.emit("goal-changed")

    def _draw_color_indicator(self, area, cr: cairo.Context, width: int, height: int) -> None:
        """Draw the color indicator circle."""
        rgba = Gdk.RGBA()
        if rgba.parse(self._color):
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha)
        else:
            cr.set_source_rgb(0.2, 0.5, 0.8) # Fallback blue
            
        # Draw circle
        radius = min(width, height) / 2
        cr.arc(width / 2, height / 2, radius, 0, 2 * 3.14159)
        cr.fill()

    def _add_subtask(self, text: str, completed: bool, end_date: str = "", id: str = None, parent_id: str = "", depth: int = 0, end_time: str = "", recurrence: str = "none", recurrence_days: str = "", created_at: str = None) -> SubTaskRow:
        """Add a sub-task row."""
        row = SubTaskRow(text, completed, end_date, id, parent_id, depth, end_time, recurrence, recurrence_days, created_at)
        row.connect("task-toggled", self._on_subtask_toggled)
        row.connect("task-changed", self._on_subtask_changed)
        row.connect("task-deleted", self._on_subtask_deleted, row)
        row.connect("reminder-set", self._on_reminder_set)
        self._subtask_rows.append(row)
        self.add_row(row)
        return row
        
    def _add_subtask_from_dict(self, task: dict) -> SubTaskRow:
        row = self._add_subtask(
            task.get("text", ""),
            task.get("completed", False),
            task.get("end_date", ""),
            task.get("id"),
            task.get("parent_id", ""),
            task.get("depth", 0),
            task.get("end_time", ""),
            task.get("recurrence", "none"),
            task.get("recurrence_days", ""),
            task.get("created_at")
        )
        if row and task.get("completion_date"):
            row._completion_date = task["completion_date"]
            row._update_days_remaining()
        return row

    def reorder_tasks(self) -> None:
        """Reorder subtask rows to show hierarchy and update indentation."""
        # This will remove all rows and re-add them in depth-first order
        # We need to preserve the "Add Task" row at the top.
        
        # 1. Identify hierarchy
        # Sort _subtask_rows before building hierarchy to ensure consistent ordering within groups
        self._subtask_rows.sort(key=lambda r: (
            r.completed,
            r.end_date == "",
            r.end_date,
            r.end_time
        ))

        tasks_by_parent = {}
        top_level = []
        rows_by_id = {row.id: row for row in self._subtask_rows}
        
        for row in self._subtask_rows:
            p_id = row.parent_id
            if not p_id or p_id not in rows_by_id:
                top_level.append(row)
            else:
                if p_id not in tasks_by_parent:
                    tasks_by_parent[p_id] = []
                tasks_by_parent[p_id].append(row)
        
        # 2. Flatten hierarchy in DFS order
        ordered_rows = []
        def dfs(rows, depth):
            for r in rows:
                r.depth = depth
                ordered_rows.append(r)
                if r.id in tasks_by_parent:
                    dfs(tasks_by_parent[r.id], depth + 1)
        
        dfs(top_level, 0)
        
        # 3. Update the UI
        # Removing and re-adding might be flickery, but it's the simplest way with Gtk.ListBox via Adw.ExpanderRow
        # Adw.ExpanderRow manages its own internal listbox.
        
        # We need to find the internal listbox to reorder.
        # Actually, since we use `add_row`, we can't easily reorder without removing.
        # Let's hope removing and re-adding is fine.
        
        # First, detach all rows EXCEPT the "Add Task" row
        for row in self._subtask_rows:
            self.remove(row)
        
        # Re-add in order AFTER the "Add Task" row
        # Adw.ExpanderRow.add_row appends. So we need to remove "Add Task" row too and re-add it at the top.
        self.remove(self._add_task_row)
        
        # Add "Add Task" row first (at the top)
        self.add_row(self._add_task_row)
        
        # Then add all task rows in order
        for row in ordered_rows:
            self.add_row(row)
        
        # Update our internal list to match the new order for next time
        self._subtask_rows = ordered_rows

    def _on_reminder_set(self, row: SubTaskRow, date_str: str) -> None:
        """Bubble up reminder-set signal."""
        self.emit("reminder-set", row.task_text, date_str)

    def _on_subtask_toggled(self, row: SubTaskRow, completed: bool) -> None:
        """Handle sub-task toggle."""
        if completed and row.recurrence != "none":
            # Generate next occurrence
            self._handle_recurrence(row)
            
        self._update_progress()
        self._check_auto_complete()
        self._update_nudge_badge()
        self.emit("goal-changed")

    def _check_auto_complete(self) -> None:
        """Auto-complete the goal when every task under it is complete."""
        tasks = self.get_tasks()
        if not tasks:
            return  # No tasks → don't auto-complete
        if self._completed:
            return  # Already complete

        if all(t.get("completed", False) for t in tasks):
            # Determine the most recent task completion date
            completion_dates = []
            for t in tasks:
                ds = t.get("completion_date") or t.get("end_date")
                if ds:
                    completion_dates.append(ds)
            if completion_dates:
                last_date = max(completion_dates)
            else:
                last_date = date.today().isoformat()

            self._completion_date = last_date
            self._completed = True
            # Update the checkbox without triggering _on_check_toggled recursively
            self.check_button.handler_block_by_func(self._on_check_toggled)
            self.check_button.set_active(True)
            self.check_button.handler_unblock_by_func(self._on_check_toggled)
            self._update_style()
            self._update_days_remaining()

    def _handle_recurrence(self, row: SubTaskRow) -> None:
        """Create the next instance of a recurring task."""
        current_date_str = row.end_date or date.today().isoformat()
        next_date = self.calculate_next_recurrence(current_date_str, row.recurrence, row.recurrence_days)
        
        if next_date:
            self._add_subtask(
                row.task_text,
                False,
                next_date.isoformat(),
                None,
                row.parent_id,
                row.depth,
                row.end_time,
                row.recurrence,
                row.recurrence_days
            )
            # Reorder to place new task correctly
            self.reorder_tasks()

    def calculate_next_recurrence(self, current_date_str: str, recurrence: str, recurrence_days: str) -> date | None:
        """Calculate the next date based on recurrence rules."""
        try:
            current_date = datetime.strptime(current_date_str, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            current_date = date.today()

        if recurrence == "daily":
            return current_date + timedelta(days=1)
        
        elif recurrence == "monthly":
            # Rough monthly jump
            month = current_date.month % 12 + 1
            year = current_date.year + (current_date.month // 12)
            try:
                return current_date.replace(year=year, month=month)
            except ValueError:
                # Handle end of month issues (e.g. Jan 31 -> Feb 28)
                return (current_date.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
                
        elif recurrence == "weekly":
            if not recurrence_days:
                return current_date + timedelta(days=7)
            
            allowed_days = [int(d) for d in recurrence_days.split(",") if d.strip()]
            if not allowed_days:
                return current_date + timedelta(days=7)
            
            # Find next allowed day
            # Gtk/Python weekday is 0-6 (Mon-Sun)
            current_weekday = current_date.weekday()
            
            for i in range(1, 8):
                next_candidate = current_date + timedelta(days=i)
                if next_candidate.weekday() in allowed_days:
                    return next_candidate
                    
        return None

    def _on_subtask_changed(self, row: SubTaskRow, text: str) -> None:
        """Handle sub-task change."""
        self._extend_end_date_to_tasks()
        self.emit("goal-changed")

    def _on_add_task(self, widget: Gtk.Widget) -> None:
        """Handle add task action."""
        text = self.task_entry.get_text().strip()
        if not text and not isinstance(widget, Gtk.Button):
            return
        possible_parents = [(row.id, row.task_text) for row in self._subtask_rows]
        dialog = EditTaskDialog(text, possible_parents=possible_parents)
        dialog.connect("save", self._on_new_task_save)
        root = self.get_root()
        if root:
            dialog.present(root)

    def _on_new_task_save(self, dialog: EditTaskDialog, text: str, end_date: str, parent_id: str, end_time: str, completion_date: str, recurrence: str, recurrence_days: str) -> None:
        """Add a task created through the quick-add field."""
        row = self._add_subtask(text, bool(completion_date), end_date=end_date, parent_id=parent_id, end_time=end_time, recurrence=recurrence, recurrence_days=recurrence_days)
        if completion_date:
            row._completion_date = completion_date
            row._update_days_remaining()
            row._update_style()
        self.task_entry.set_text("")
        self._extend_end_date_to_tasks()
        self.reorder_tasks()
        self._update_progress()
        self._check_auto_complete()
        self._update_nudge_badge()
        self.emit("goal-changed")

    def _extend_end_date_to_tasks(self) -> None:
        """Keep the goal end date at least as late as every task date."""
        task_dates = []
        for task in self._subtask_rows:
            if not task.end_date:
                continue
            try:
                task_dates.append(datetime.strptime(task.end_date, "%Y-%m-%d").date())
            except (TypeError, ValueError):
                continue

        if not task_dates:
            return

        latest_task_date = max(task_dates)
        try:
            goal_date = datetime.strptime(self._end_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            goal_date = None

        if goal_date is None or latest_task_date > goal_date:
            self._end_date = latest_task_date.isoformat()
            self._update_days_remaining()

    def _on_subtask_deleted(self, subtask_row: SubTaskRow, row: SubTaskRow) -> None:
        """Handle sub-task deletion and notify MainWindow for undo support."""
        snapshot = {
            "id": row.id,
            "parent_id": row.parent_id,
            "text": row.task_text,
            "completed": row.completed,
            "end_date": row.end_date,
            "end_time": row.end_time,
            "completion_date": getattr(row, "_completion_date", ""),
            "created_at": row.created_at,
            "recurrence": row.recurrence,
            "recurrence_days": row.recurrence_days,
        }
        if row in self._subtask_rows:
            self._subtask_rows.remove(row)
        self.remove(row)
        self._update_progress()
        self._update_nudge_badge()
        self.emit("subtask-deleted", snapshot)
        self.emit("goal-changed")

    def _sync_numeric_controls(self) -> None:
        """Show -1/+1 controls only for numeric target goals."""
        is_num = self._goal_type == "numeric"
        if hasattr(self, "dec_button"):
            self.dec_button.set_visible(is_num)
        if hasattr(self, "inc_button"):
            self.inc_button.set_visible(is_num)

    def _adjust_numeric(self, delta: float) -> None:
        """Increment or decrement numeric goal progress."""
        if self._goal_type != "numeric":
            return
        new_val = max(0.0, self._current_value + delta)
        self._current_value = new_val
        if self._current_value >= self._target_value and not self._completed:
            self._completed = True
            self._completion_date = date.today().isoformat()
            self.check_button.handler_block_by_func(self._on_check_toggled)
            self.check_button.set_active(True)
            self.check_button.handler_unblock_by_func(self._on_check_toggled)
            self._update_style()
            self._update_days_remaining()
        elif self._current_value < self._target_value and self._completed:
            self._completed = False
            self._completion_date = ""
            self.check_button.handler_block_by_func(self._on_check_toggled)
            self.check_button.set_active(False)
            self.check_button.handler_unblock_by_func(self._on_check_toggled)
            self._update_style()
            self._update_days_remaining()
        self._update_progress()
        self._update_nudge_badge()
        self.emit("goal-changed")

    def _on_quick_reschedule(self, new_date_str: str) -> None:
        """Reschedule this goal to a new date."""
        self._end_date = new_date_str
        self._update_days_remaining()
        self.emit("goal-changed")

    def needs_breakdown(self) -> bool:
        """Return True if active checklist goal has no tasks."""
        return not self._completed and self._goal_type == "checklist" and len(self._subtask_rows) == 0

    def is_stalled(self, days_threshold: int = 14) -> bool:
        """Return True if active checklist goal has tasks but no activity in 14+ days."""
        if self._completed or self._goal_type != "checklist" or len(self._subtask_rows) == 0:
            return False
        today = date.today()
        recent_dates = []
        for row in self._subtask_rows:
            if row.completed and getattr(row, "_completion_date", ""):
                try:
                    recent_dates.append(datetime.strptime(row._completion_date[:10], "%Y-%m-%d").date())
                except (ValueError, TypeError):
                    pass
            elif row.created_at:
                try:
                    recent_dates.append(datetime.fromisoformat(row.created_at).date())
                except (ValueError, TypeError):
                    pass
        if not recent_dates:
            try:
                created_d = datetime.fromisoformat(self._created_at).date()
                return (today - created_d).days >= days_threshold
            except (ValueError, TypeError):
                return False
        return (today - max(recent_dates)).days >= days_threshold

    def _update_nudge_badge(self) -> None:
        """Show a subtle coaching nudge when a goal needs breakdown or is stalled."""
        if not hasattr(self, "nudge_label"):
            return
        if self.needs_breakdown():
            self.nudge_label.set_label("Needs Breakdown")
            self.nudge_label.set_tooltip_text("Add at least one small next action to get started")
            self.nudge_label.set_visible(True)
        elif self.is_stalled():
            self.nudge_label.set_label("Stalled 14d+")
            self.nudge_label.set_tooltip_text("No task activity in the last 14 days")
            self.nudge_label.set_visible(True)
        else:
            self.nudge_label.set_visible(False)

    def _on_check_toggled(self, button: Gtk.CheckButton) -> None:
        self._completed = button.get_active()
        if self._completed:
            self._completion_date = date.today().isoformat()
        else:
            self._completion_date = ""
        self._update_style()
        self._update_days_remaining()
        self._update_nudge_badge()
        self.emit("goal-changed")

    def _on_edit_clicked(self, button: Gtk.Button) -> None:
        self.emit("edit-requested")

    def _update_priority_badge(self) -> None:
        """Display a subtle priority badge for High or Low priority goals."""
        if not hasattr(self, "priority_badge"):
            return
        self.priority_badge.remove_css_class("error")
        self.priority_badge.remove_css_class("dim-label")
        if self._priority == "high":
            self.priority_badge.set_label("HIGH")
            self.priority_badge.add_css_class("error")
            self.priority_badge.set_visible(True)
        elif self._priority == "low":
            self.priority_badge.set_label("LOW")
            self.priority_badge.add_css_class("dim-label")
            self.priority_badge.set_visible(True)
        else:
            self.priority_badge.set_visible(False)

    def _on_delete_clicked(self, button: Gtk.Button) -> None:
        """Delete goal immediately (recoverable via Undo toast in MainWindow)."""
        self.emit("goal-deleted")

    def _update_style(self) -> None:
        if self._completed:
            self.add_css_class("dim-label")
        else:
            self.remove_css_class("dim-label")

    def _update_progress(self) -> None:
        """Update the percentage completion label based on sub-tasks or numeric target."""
        if self._goal_type == "numeric":
            target = max(1.0, self._target_value)
            percentage = min(100, int((self._current_value / target) * 100))
            unit_suffix = f" {self._unit}" if self._unit else ""
            self.progress_label.set_label(f"{percentage}%")
            self.count_label.set_label(f"{_format_num(self._current_value)}/{_format_num(target)}{unit_suffix}")
            self._update_subtitle()
            return

        tasks = self.get_tasks()
        if not tasks:
            self.progress_label.set_label("0%")
            self.count_label.set_label("0/0")
            self._update_subtitle()
            return
        
        completed_count = sum(1 for t in tasks if t.get("completed", False))
        total_count = len(tasks)
        percentage = int((completed_count / total_count) * 100)
        self.progress_label.set_label(f"{percentage}%")
        self.count_label.set_label(f"{completed_count}/{total_count}")
        self._update_subtitle()

    def _update_subtitle(self) -> None:
        """Update the consolidated subtitle with all details."""
        lines = []
        if self._description:
            lines.append(GLib.markup_escape_text(self._description))
        
        details = []
        if self._category:
            details.append(f"<b>Category:</b> {GLib.markup_escape_text(self._category)}")
        if self._priority != "medium":
            details.append(f"<b>Priority:</b> {self._priority.capitalize()}")
        details.append(f"<b>Progress:</b> {self.progress_label.get_label()}")
        if self._goal_type == "numeric":
            details.append(f"<b>Target:</b> {self.count_label.get_label()}")
        else:
            details.append(f"<b>Tasks:</b> {self.count_label.get_label()}")
        try:
            pct = int(self.progress_label.get_label().rstrip("%"))
            if pct >= 100:
                details.append("<b>Milestone:</b> 100%")
            elif pct >= 75:
                details.append("<b>Milestone:</b> 75%")
            elif pct >= 50:
                details.append("<b>Milestone:</b> 50%")
            elif pct >= 25:
                details.append("<b>Milestone:</b> 25%")
        except ValueError:
            pass
        if self._notes:
            details.append(f"<b>Notes:</b> {len(self._notes)}")
        details.append(f"<b>Age:</b> {self.days_label.get_label()}")
        
        status = self.remaining_label.get_label()
        if status:
            details.append(f"<b>Status:</b> {status}")
        if self._rolled_over_from and self._rolled_over_from < self._target_year:
            details.append(f"<b>Carried from:</b> {self._rolled_over_from}")
        
        lines.append(" | ".join(details))
        
        self.set_subtitle("\n".join(lines))
    def _update_days_elapsed(self) -> None:
        """Update the days elapsed label based on creation date."""
        try:
            created_date = datetime.fromisoformat(self._created_at).date()
            today = date.today()
            days = (today - created_date).days
            self.days_label.set_label(f"{days}d")
            self._update_subtitle()
        except (ValueError, TypeError):
            self.days_label.set_label("0d")

    def _update_days_remaining(self) -> None:
        """Update the days remaining label based on end date and completion status."""
        if self._completed:
            if self._completion_date:
                self.remaining_label.set_label(f"Completed on {self._completion_date}")
            else:
                self.remaining_label.set_label("Completed")
            self.remaining_label.remove_css_class("error")
            if hasattr(self, "reschedule_button"):
                self.reschedule_button.set_visible(False)
            self._update_subtitle()
            return

        if not self._end_date:
            self.remaining_label.set_label("")
            if hasattr(self, "reschedule_button"):
                self.reschedule_button.set_visible(False)
            self._update_subtitle()
            return

        is_overdue = False
        try:
            end_date = datetime.strptime(self._end_date, "%Y-%m-%d").date()
            today = date.today()
            days = (end_date - today).days
            
            if days < 0:
                self.remaining_label.set_label(f"Overdue by {abs(days)}d")
                self.remaining_label.add_css_class("error")
                is_overdue = True
            else:
                self.remaining_label.set_label(f"{days}d left")
                self.remaining_label.remove_css_class("error")
                
        except (ValueError, TypeError):
            self.remaining_label.set_label("")

        if hasattr(self, "reschedule_button"):
            self.reschedule_button.set_visible(is_overdue)
        
        self._update_subtitle()
