"""Edit dialog for Goal details."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Gdk, GObject, GLib
from datetime import datetime, date


GOAL_TEMPLATES = [
    {
        "label": "Custom (Blank)",
        "goal_type": "checklist",
        "target_value": 10.0,
        "unit": "",
        "category": "",
        "priority": "medium",
        "tasks": [],
    },
    {
        "label": "Read a Book (Numeric · pages)",
        "goal_type": "numeric",
        "target_value": 300.0,
        "unit": "pages",
        "category": "Learning",
        "priority": "medium",
        "tasks": [],
    },
    {
        "label": "Fitness Habit (Numeric · workouts)",
        "goal_type": "numeric",
        "target_value": 50.0,
        "unit": "workouts",
        "category": "Health",
        "priority": "high",
        "tasks": [],
    },
    {
        "label": "Learn a Skill (4 Milestones)",
        "goal_type": "checklist",
        "target_value": 10.0,
        "unit": "",
        "category": "Learning",
        "priority": "medium",
        "tasks": [
            "Gather core resources & plan",
            "Complete fundamentals",
            "Build a hands-on practice project",
            "Review, refine & document takeaways",
        ],
    },
    {
        "label": "Project Launch (Checklist)",
        "goal_type": "checklist",
        "target_value": 10.0,
        "unit": "",
        "category": "Work",
        "priority": "high",
        "tasks": [
            "Define scope & success criteria",
            "Build MVP / first draft",
            "Test & gather feedback",
            "Ship & announce",
        ],
    },
]

CATEGORY_PRESETS = ("Work", "Health", "Learning", "Finance", "Personal")
PRIORITY_OPTIONS = ("high", "medium", "low")
PRIORITY_LABELS = ("High", "Medium", "Low")


class EditGoalDialog(Adw.Dialog):
    """Dialog for editing goal title, description, and end date."""

    __gtype_name__ = "EditGoalDialog"

    __gsignals__ = {
        "save": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str, str, str, str, str, str, float, float, str, int)),  # title, description, end_date, parent_id, color, end_time, completion_date, goal_type, current_value, target_value, unit, target_year
    }

    def __init__(self, title: str = "", description: str = "", end_date: str = "", parent_id: str = "", color: str = "", possible_parents: list[tuple[str, str]] = None, end_time: str = "", completion_date: str = "", goal_type: str = "checklist", current_value: float = 0.0, target_value: float = 10.0, unit: str = "", target_year: int = None, priority: str = "medium", category: str = "", notes: list[dict] = None, is_new: bool = False):
        super().__init__()

        self._parent_id = parent_id
        self._possible_parents = possible_parents or [] # List of (id, title)
        self._initial_color = color or "rgb(53,132,228)"
        self._chosen_time = end_time
        self._chosen_completion_date = completion_date
        self._goal_type = goal_type or "checklist"
        self._current_value = float(current_value or 0.0)
        self._target_value = float(target_value or 10.0)
        self._unit = unit or ""
        self._target_year = int(target_year) if target_year else date.today().year
        self._priority = priority if priority in PRIORITY_OPTIONS else "medium"
        self._category = category or ""
        self._notes = [dict(n) for n in (notes or [])]
        self._template_tasks = []
        self._is_new = is_new

        self.set_title("New Goal" if is_new else "Edit Goal")
        self.set_content_width(460)
        self.set_content_height(680)

        # Main layout
        toolbar_view = Adw.ToolbarView()
        self.set_child(toolbar_view)

        # Header bar
        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)

        cancel_button = Gtk.Button(label="Cancel")
        cancel_button.connect("clicked", lambda b: self.close())
        header.pack_start(cancel_button)

        save_button = Gtk.Button(label="Save")
        save_button.add_css_class("suggested-action")
        save_button.connect("clicked", self._on_save_clicked)
        header.pack_end(save_button)

        toolbar_view.add_top_bar(header)

        # Content
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        toolbar_view.set_content(scrolled)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(400)
        scrolled.set_child(clamp)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content_box.set_margin_top(24)
        content_box.set_margin_bottom(24)
        content_box.set_margin_start(12)
        content_box.set_margin_end(12)
        clamp.set_child(content_box)

        # Template selector (shown when creating a new goal)
        if self._is_new:
            tpl_group = Adw.PreferencesGroup()
            tpl_group.set_title("Template (Optional)")
            content_box.append(tpl_group)

            self.template_row = Adw.ComboRow()
            self.template_row.set_title("Goal Template")
            tpl_model = Gtk.StringList()
            for tpl in GOAL_TEMPLATES:
                tpl_model.append(tpl["label"])
            self.template_row.set_model(tpl_model)
            self.template_row.set_selected(0)
            self.template_row.connect("notify::selected", self._on_template_changed)
            tpl_group.add(self.template_row)

        # Title group
        title_group = Adw.PreferencesGroup()
        title_group.set_title("Goal Title")
        content_box.append(title_group)

        self.title_row = Adw.EntryRow()
        self.title_row.set_title("Title")
        self.title_row.set_text(title)
        title_group.add(self.title_row)

        # Description group
        desc_group = Adw.PreferencesGroup()
        desc_group.set_title("Description")
        content_box.append(desc_group)

        self.desc_row = Adw.EntryRow()
        self.desc_row.set_title("Description")
        self.desc_row.set_text(description)
        desc_group.add(self.desc_row)

        # End date group (Required)
        date_group = Adw.PreferencesGroup()
        date_group.set_title("Timeline &amp; Year")
        content_box.append(date_group)

        self.year_row = Adw.ActionRow()
        self.year_row.set_title("Goal Year")
        self.year_row.set_subtitle("Year this goal belongs to")
        self.year_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(value=self._target_year, lower=2020, upper=2100, step_increment=1)
        )
        self.year_spin.set_numeric(True)
        self.year_spin.set_digits(0)
        self.year_spin.set_valign(Gtk.Align.CENTER)
        self.year_row.add_suffix(self.year_spin)
        date_group.add(self.year_row)

        self._chosen_date = end_date

        self.date_row = Adw.ActionRow()
        self.date_row.set_title("End Date")
        self.date_row.set_subtitle(self._chosen_date or "No date set")
        date_group.add(self.date_row)

        # Date picker button
        self.pick_date_btn = Gtk.Button()
        self.pick_date_btn.set_icon_name("calendar-symbolic")
        self.pick_date_btn.set_valign(Gtk.Align.CENTER)
        self.pick_date_btn.add_css_class("flat")
        self.pick_date_btn.connect("clicked", self._on_pick_date_clicked)
        self.date_row.add_suffix(self.pick_date_btn)

        # Clear date button
        clear_date_btn = Gtk.Button(label="Clear")
        clear_date_btn.add_css_class("flat")
        clear_date_btn.set_valign(Gtk.Align.CENTER)
        clear_date_btn.connect("clicked", self._on_clear_date_clicked)
        self.date_row.add_suffix(clear_date_btn)

        # End time group (optional)
        time_group = Adw.PreferencesGroup()
        time_group.set_title("End Time (Optional)")
        content_box.append(time_group)

        self.time_row = Adw.ActionRow()
        self.time_row.set_title("End Time")
        self.time_row.set_subtitle(end_time or "No time set")
        time_group.add(self.time_row)

        # Time picker button
        self.pick_time_btn = Gtk.Button()
        self.pick_time_btn.set_icon_name("document-properties-symbolic")
        self.pick_time_btn.set_valign(Gtk.Align.CENTER)
        self.pick_time_btn.add_css_class("flat")
        self.pick_time_btn.connect("clicked", self._on_pick_time_clicked)
        self.time_row.add_suffix(self.pick_time_btn)

        # Clear time button
        clear_time_btn = Gtk.Button(label="Clear")
        clear_time_btn.add_css_class("flat")
        clear_time_btn.set_valign(Gtk.Align.CENTER)
        clear_time_btn.connect("clicked", self._on_clear_time_clicked)
        self.time_row.add_suffix(clear_time_btn)

        # Completion date group (optional)
        comp_date_group = Adw.PreferencesGroup()
        comp_date_group.set_title("Completion Date (Optional)")
        content_box.append(comp_date_group)

        self.comp_date_row = Adw.ActionRow()
        self.comp_date_row.set_title("Completion Date")
        self.comp_date_row.set_subtitle(completion_date or "Not completed")
        comp_date_group.add(self.comp_date_row)

        # Completion date picker button
        self.pick_comp_date_btn = Gtk.Button()
        self.pick_comp_date_btn.set_icon_name("calendar-check-symbolic")
        self.pick_comp_date_btn.set_valign(Gtk.Align.CENTER)
        self.pick_comp_date_btn.add_css_class("flat")
        self.pick_comp_date_btn.connect("clicked", self._on_pick_comp_date_clicked)
        self.comp_date_row.add_suffix(self.pick_comp_date_btn)

        # Clear completion date button
        clear_comp_date_btn = Gtk.Button(label="Clear")
        clear_comp_date_btn.add_css_class("flat")
        clear_comp_date_btn.set_valign(Gtk.Align.CENTER)
        clear_comp_date_btn.connect("clicked", self._on_clear_comp_date_clicked)
        self.comp_date_row.add_suffix(clear_comp_date_btn)

        # Parent Selection group (Optional)
        parent_group = Adw.PreferencesGroup()
        parent_group.set_title("Dependency")
        content_box.append(parent_group)

        self.parent_row = Adw.ComboRow()
        self.parent_row.set_title("Parent Goal")
        self.parent_row.set_subtitle("Optional: Select a goal this one depends on")
        
        # Add "None" option
        model = Gtk.StringList()
        model.append("None")
        
        selected_index = 0
        for i, (p_id, p_title) in enumerate(self._possible_parents):
            model.append(p_title)
            if p_id == self._parent_id:
                selected_index = i + 1
        
        self.parent_row.set_model(model)
        self.parent_row.set_selected(selected_index)
        parent_group.add(self.parent_row)

        # Appearance group
        appearance_group = Adw.PreferencesGroup()
        appearance_group.set_title("Appearance")
        content_box.append(appearance_group)
        
        self.color_row = Adw.ActionRow()
        self.color_row.set_title("Goal Color")
        appearance_group.add(self.color_row)
        
        self.color_button = Gtk.ColorButton()
        self.color_button.set_valign(Gtk.Align.CENTER)
        
        # Set initial color
        color = Gdk.RGBA()
        if color.parse(self._initial_color):
            self.color_button.set_rgba(color)
            
        self.color_row.add_suffix(self.color_button)

        # Goal Tracking Type group (Checklist vs Numeric Target)
        tracking_group = Adw.PreferencesGroup()
        tracking_group.set_title("Progress Tracking")
        content_box.append(tracking_group)

        self.goal_type_row = Adw.ComboRow()
        self.goal_type_row.set_title("Tracking Mode")
        type_model = Gtk.StringList()
        type_model.append("Task Checklist")
        type_model.append("Numeric Target")
        self.goal_type_row.set_model(type_model)
        self.goal_type_row.set_selected(1 if self._goal_type == "numeric" else 0)
        self.goal_type_row.connect("notify::selected", self._on_goal_type_changed)
        tracking_group.add(self.goal_type_row)

        self.current_row = Adw.ActionRow()
        self.current_row.set_title("Current Progress")
        self.current_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(value=self._current_value, lower=0, upper=1000000, step_increment=1)
        )
        self.current_spin.set_numeric(True)
        self.current_spin.set_digits(1 if self._current_value % 1 else 0)
        self.current_spin.set_valign(Gtk.Align.CENTER)
        self.current_row.add_suffix(self.current_spin)
        tracking_group.add(self.current_row)

        self.target_row = Adw.ActionRow()
        self.target_row.set_title("Target Value")
        self.target_spin = Gtk.SpinButton(
            adjustment=Gtk.Adjustment(value=max(1.0, self._target_value), lower=1, upper=1000000, step_increment=1)
        )
        self.target_spin.set_numeric(True)
        self.target_spin.set_digits(1 if self._target_value % 1 else 0)
        self.target_spin.set_valign(Gtk.Align.CENTER)
        self.target_row.add_suffix(self.target_spin)
        tracking_group.add(self.target_row)

        self.unit_row = Adw.EntryRow()
        self.unit_row.set_title("Unit (optional, e.g. pages, km, workouts)")
        self.unit_row.set_text(self._unit)
        tracking_group.add(self.unit_row)

        self._sync_tracking_visibility()

        # Priority & Category group
        org_group = Adw.PreferencesGroup()
        org_group.set_title("Priority &amp; Category")
        content_box.append(org_group)

        self.priority_row = Adw.ComboRow()
        self.priority_row.set_title("Priority")
        prio_model = Gtk.StringList()
        for label in PRIORITY_LABELS:
            prio_model.append(label)
        self.priority_row.set_model(prio_model)
        self.priority_row.set_selected(PRIORITY_OPTIONS.index(self._priority))
        org_group.add(self.priority_row)

        self.category_row = Adw.EntryRow()
        self.category_row.set_title("Category / Tag")
        self.category_row.set_text(self._category)
        org_group.add(self.category_row)

        presets_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        presets_box.set_margin_top(6)
        for preset in CATEGORY_PRESETS:
            chip = Gtk.Button(label=preset)
            chip.add_css_class("pill")
            chip.add_css_class("flat")
            chip.connect("clicked", lambda _b, name=preset: self.category_row.set_text(name))
            presets_box.append(chip)
        org_group.add(presets_box)

        # Check-in Notes & Reflections group
        notes_group = Adw.PreferencesGroup()
        notes_group.set_title("Check-in Notes")
        notes_group.set_description("Log dated progress notes shown in Year in Review")
        content_box.append(notes_group)

        note_add_row = Adw.EntryRow()
        note_add_row.set_title("Add a check-in note...")
        add_note_btn = Gtk.Button()
        add_note_btn.set_icon_name("list-add-symbolic")
        add_note_btn.set_valign(Gtk.Align.CENTER)
        add_note_btn.add_css_class("flat")
        add_note_btn.connect("clicked", lambda _b: self._on_add_note(note_add_row))
        note_add_row.connect("entry-activated", lambda r: self._on_add_note(r))
        note_add_row.add_suffix(add_note_btn)
        notes_group.add(note_add_row)

        self._notes_list = Gtk.ListBox()
        self._notes_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._notes_list.add_css_class("boxed-list")
        self._notes_list.set_margin_top(6)
        notes_group.add(self._notes_list)
        self._rebuild_notes_list()

    def _on_pick_date_clicked(self, button: Gtk.Button) -> None:
        """Open a calendar popover."""
        print("Pick Date clicked")
        self._popover = Gtk.Popover()
        self._popover.set_parent(button)
        self._popover.set_autohide(True)
        
        calendar = Gtk.Calendar()
        # Set existing date if any
        if self._chosen_date:
            try:
                dt = datetime.strptime(self._chosen_date, "%Y-%m-%d")
                gdt = GLib.DateTime.new_local(dt.year, dt.month, dt.day, 0, 0, 0)
                calendar.select_day(gdt)
                print(f"Calendar pre-selected: {self._chosen_date}")
            except Exception as e:
                print(f"Error setting calendar date: {e}")
        else:
            sel_year = int(self.year_spin.get_value())
            if sel_year != date.today().year:
                gdt = GLib.DateTime.new_local(sel_year, 12, 31, 0, 0, 0)
                calendar.select_day(gdt)
                
        calendar.connect("day-selected", self._on_day_selected, self._popover)
        self._popover.set_child(calendar)
        self._popover.popup()

    def _on_day_selected(self, calendar: Gtk.Calendar, popover: Gtk.Popover) -> None:
        """Handle date selection in calendar."""
        gdt = calendar.get_date()
        year = gdt.get_year()
        month = gdt.get_month()
        day = gdt.get_day_of_month()
        
        self._chosen_date = f"{year:04d}-{month:02d}-{day:02d}"
        print(f"Date selected: {self._chosen_date}")
        self.date_row.set_subtitle(self._chosen_date)
        popover.popdown()

    def _on_clear_date_clicked(self, button: Gtk.Button) -> None:
        """Clear the chosen date."""
        self._chosen_date = ""
        self.date_row.set_subtitle("No date set")

    def _on_pick_comp_date_clicked(self, button: Gtk.Button) -> None:
        """Open a calendar popover for completion date."""
        self._comp_popover = Gtk.Popover()
        self._comp_popover.set_parent(button)
        self._comp_popover.set_autohide(True)
        
        calendar = Gtk.Calendar()
        if self._chosen_completion_date:
            try:
                dt = datetime.strptime(self._chosen_completion_date, "%Y-%m-%d")
                gdt = GLib.DateTime.new_local(dt.year, dt.month, dt.day, 0, 0, 0)
                calendar.select_day(gdt)
            except: pass
                
        calendar.connect("day-selected", self._on_comp_day_selected, self._comp_popover)
        self._comp_popover.set_child(calendar)
        self._comp_popover.popup()

    def _on_comp_day_selected(self, calendar: Gtk.Calendar, popover: Gtk.Popover) -> None:
        """Handle completion date selection."""
        gdt = calendar.get_date()
        self._chosen_completion_date = f"{gdt.get_year():04d}-{gdt.get_month():02d}-{gdt.get_day_of_month():02d}"
        self.comp_date_row.set_subtitle(self._chosen_completion_date)
        popover.popdown()

    def _on_clear_comp_date_clicked(self, button: Gtk.Button) -> None:
        """Clear the completion date."""
        self._chosen_completion_date = ""
        self.comp_date_row.set_subtitle("Not completed")

    def _on_pick_time_clicked(self, button: Gtk.Button) -> None:
        """Open a time picker popover."""
        self._time_popover = Gtk.Popover()
        self._time_popover.set_parent(button)
        self._time_popover.set_autohide(True)

        # Time picker box
        time_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        time_box.set_margin_top(12)
        time_box.set_margin_bottom(12)
        time_box.set_margin_start(12)
        time_box.set_margin_end(12)

        # Hour spin button
        hour_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hour_label = Gtk.Label(label="Hour:")
        hour_label.set_size_request(40, -1)
        hour_adjustment = Gtk.Adjustment(value=0, lower=0, upper=23, step_increment=1)
        self.hour_spin = Gtk.SpinButton(adjustment=hour_adjustment)
        self.hour_spin.set_numeric(True)
        self.hour_spin.set_digits(0)
        hour_box.append(hour_label)
        hour_box.append(self.hour_spin)

        # Minute spin button
        minute_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        minute_label = Gtk.Label(label="Minute:")
        minute_label.set_size_request(40, -1)
        minute_adjustment = Gtk.Adjustment(value=0, lower=0, upper=59, step_increment=1)
        self.minute_spin = Gtk.SpinButton(adjustment=minute_adjustment)
        self.minute_spin.set_numeric(True)
        self.minute_spin.set_digits(0)
        minute_box.append(minute_label)
        minute_box.append(self.minute_spin)

        # Parse existing time if available
        if self._chosen_time:
            try:
                parts = self._chosen_time.split(":")
                self.hour_spin.set_value(int(parts[0]))
                self.minute_spin.set_value(int(parts[1]))
            except (ValueError, IndexError):
                pass

        time_box.append(hour_box)
        time_box.append(minute_box)

        # OK button
        ok_button = Gtk.Button(label="OK")
        ok_button.add_css_class("suggested-action")
        ok_button.connect("clicked", self._on_time_selected, self._time_popover)
        time_box.append(ok_button)

        self._time_popover.set_child(time_box)
        self._time_popover.popup()

    def _on_time_selected(self, button: Gtk.Button, popover: Gtk.Popover) -> None:
        """Handle time selection."""
        hour = int(self.hour_spin.get_value())
        minute = int(self.minute_spin.get_value())
        self._chosen_time = f"{hour:02d}:{minute:02d}"
        self.time_row.set_subtitle(self._chosen_time)
        popover.popdown()

    @property
    def priority(self) -> str:
        return self._priority

    @property
    def category(self) -> str:
        return self._category

    @property
    def notes(self) -> list[dict]:
        return list(self._notes)

    @property
    def template_tasks(self) -> list[str]:
        return list(self._template_tasks)

    def _on_template_changed(self, row: Adw.ComboRow, _pspec) -> None:
        idx = row.get_selected()
        if idx < 0 or idx >= len(GOAL_TEMPLATES):
            return
        tpl = GOAL_TEMPLATES[idx]
        self.goal_type_row.set_selected(1 if tpl["goal_type"] == "numeric" else 0)
        self.target_spin.set_value(tpl["target_value"])
        self.unit_row.set_text(tpl["unit"])
        self.category_row.set_text(tpl["category"])
        self.priority_row.set_selected(PRIORITY_OPTIONS.index(tpl["priority"]))
        self._template_tasks = list(tpl["tasks"])

    def _on_add_note(self, entry_row: Adw.EntryRow) -> None:
        text = entry_row.get_text().strip()
        if not text:
            return
        self._notes.append({"date": date.today().isoformat(), "text": text})
        entry_row.set_text("")
        self._rebuild_notes_list()

    def _rebuild_notes_list(self) -> None:
        child = self._notes_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self._notes_list.remove(child)
            child = nxt

        if not self._notes:
            self._notes_list.set_visible(False)
            return

        self._notes_list.set_visible(True)
        for idx, note in enumerate(self._notes):
            row = Adw.ActionRow()
            row.set_title(GLib.markup_escape_text(note.get("text", "")))
            row.set_title_lines(0)
            row.set_subtitle(note.get("date", ""))
            del_btn = Gtk.Button()
            del_btn.set_icon_name("user-trash-symbolic")
            del_btn.set_valign(Gtk.Align.CENTER)
            del_btn.add_css_class("flat")
            del_btn.add_css_class("circular")
            del_btn.connect("clicked", lambda _b, i=idx: self._remove_note(i))
            row.add_suffix(del_btn)
            self._notes_list.append(row)

    def _remove_note(self, index: int) -> None:
        if 0 <= index < len(self._notes):
            self._notes.pop(index)
            self._rebuild_notes_list()

    def _on_goal_type_changed(self, row: Adw.ComboRow, pspec) -> None:
        self._sync_tracking_visibility()

    def _sync_tracking_visibility(self) -> None:
        is_numeric = self.goal_type_row.get_selected() == 1
        self.current_row.set_visible(is_numeric)
        self.target_row.set_visible(is_numeric)
        self.unit_row.set_visible(is_numeric)

    def _on_clear_time_clicked(self, button: Gtk.Button) -> None:
        """Clear the chosen time."""
        self._chosen_time = ""
        self.time_row.set_subtitle("No time set")

    def _on_save_clicked(self, button: Gtk.Button) -> None:
        """Handle save button click."""
        title = self.title_row.get_text().strip()
        description = self.desc_row.get_text().strip()
        end_date = self._chosen_date

        if not title:
            dialog = Adw.AlertDialog(
                heading="Missing Title",
                body="Please enter a title for the goal."
            )
            dialog.add_response("ok", "OK")
            dialog.set_default_response("ok")
            dialog.present(self)
            return

        if not end_date:
            dialog = Adw.AlertDialog(
                heading="Missing End Date",
                body="Goals without an end date will remain Dreams"
            )
            dialog.add_response("ok", "OK")
            dialog.set_default_response("ok")
            dialog.present(self)
            return

        parent_idx = self.parent_row.get_selected()
        if parent_idx == 0 or parent_idx > len(self._possible_parents):
            parent_id = ""
        else:
            parent_id = self._possible_parents[parent_idx - 1][0]
        
        color = self.color_button.get_rgba().to_string()
        goal_type = "numeric" if self.goal_type_row.get_selected() == 1 else "checklist"
        current_val = float(self.current_spin.get_value())
        target_val = float(self.target_spin.get_value())
        unit = self.unit_row.get_text().strip()
        target_year = int(self.year_spin.get_value())
        prio_idx = self.priority_row.get_selected()
        self._priority = PRIORITY_OPTIONS[prio_idx] if 0 <= prio_idx < len(PRIORITY_OPTIONS) else "medium"
        self._category = self.category_row.get_text().strip()
        self.emit("save", title, description, end_date, parent_id, color, self._chosen_time, self._chosen_completion_date, goal_type, current_val, target_val, unit, target_year)
        self.close()


class EditTaskDialog(Adw.Dialog):
    """Dialog for editing a sub-task."""

    __gtype_name__ = "EditTaskDialog"

    __gsignals__ = {
        "save": (GObject.SignalFlags.RUN_FIRST, None, (str, str, str, str, str, str, str)),  # text, end_date, parent_id, end_time, completion_date, recurrence, recurrence_days
    }

    def __init__(self, text: str = "", end_date: str = "", parent_id: str = "", possible_parents: list[tuple[str, str]] = None, end_time: str = "", completion_date: str = "", recurrence: str = "none", recurrence_days: str = ""):
        super().__init__()

        self._parent_id = parent_id
        self._possible_parents = possible_parents or []
        self._chosen_time = end_time
        self._chosen_completion_date = completion_date
        self._recurrence = recurrence or "none"
        self._recurrence_days = recurrence_days or ""

        self.set_title("Edit Task")
        self.set_content_width(400)
        self.set_content_height(500)

        # Main layout
        toolbar_view = Adw.ToolbarView()
        self.set_child(toolbar_view)

        # Header bar
        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)

        cancel_button = Gtk.Button(label="Cancel")
        cancel_button.connect("clicked", lambda b: self.close())
        header.pack_start(cancel_button)

        save_button = Gtk.Button(label="Save")
        save_button.add_css_class("suggested-action")
        save_button.connect("clicked", self._on_save_clicked)
        header.pack_end(save_button)

        toolbar_view.add_top_bar(header)

        # Content
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        toolbar_view.set_content(scrolled)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(400)
        scrolled.set_child(clamp)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content_box.set_margin_top(24)
        content_box.set_margin_bottom(24)
        content_box.set_margin_start(12)
        content_box.set_margin_end(12)
        clamp.set_child(content_box)

        # Task text group
        group = Adw.PreferencesGroup()
        group.set_title("Task")
        content_box.append(group)

        self.text_row = Adw.EntryRow()
        self.text_row.set_title("Task Description")
        self.text_row.set_text(text)
        group.add(self.text_row)

        # End date group (Required)
        date_group = Adw.PreferencesGroup()
        date_group.set_title("End Date (Required)")
        content_box.append(date_group)

        self._chosen_date = end_date

        self.date_row = Adw.ActionRow()
        self.date_row.set_title("End Date")
        self.date_row.set_subtitle(self._chosen_date or "No date set")
        date_group.add(self.date_row)

        # Date picker button
        self.pick_date_btn = Gtk.Button()
        self.pick_date_btn.set_icon_name("calendar-symbolic")
        self.pick_date_btn.set_valign(Gtk.Align.CENTER)
        self.pick_date_btn.add_css_class("flat")
        self.pick_date_btn.connect("clicked", self._on_pick_date_clicked)
        self.date_row.add_suffix(self.pick_date_btn)

        # Clear date button
        clear_date_btn = Gtk.Button(label="Clear")
        clear_date_btn.add_css_class("flat")
        clear_date_btn.set_valign(Gtk.Align.CENTER)
        clear_date_btn.connect("clicked", self._on_clear_date_clicked)
        self.date_row.add_suffix(clear_date_btn)

        # End time group (optional)
        time_group = Adw.PreferencesGroup()
        time_group.set_title("End Time (Optional)")
        content_box.append(time_group)

        self.time_row = Adw.ActionRow()
        self.time_row.set_title("End Time")
        self.time_row.set_subtitle(end_time or "No time set")
        time_group.add(self.time_row)

        # Time picker button
        self.pick_time_btn = Gtk.Button()
        self.pick_time_btn.set_icon_name("document-properties-symbolic")
        self.pick_time_btn.set_valign(Gtk.Align.CENTER)
        self.pick_time_btn.add_css_class("flat")
        self.pick_time_btn.connect("clicked", self._on_pick_time_clicked)
        self.time_row.add_suffix(self.pick_time_btn)

        # Clear time button
        clear_time_btn = Gtk.Button(label="Clear")
        clear_time_btn.add_css_class("flat")
        clear_time_btn.set_valign(Gtk.Align.CENTER)
        clear_time_btn.connect("clicked", self._on_clear_time_clicked)
        self.time_row.add_suffix(clear_time_btn)

        # Completion date group (optional)
        comp_date_group = Adw.PreferencesGroup()
        comp_date_group.set_title("Completion Date (Optional)")
        content_box.append(comp_date_group)

        self.comp_date_row = Adw.ActionRow()
        self.comp_date_row.set_title("Completion Date")
        self.comp_date_row.set_subtitle(completion_date or "Not completed")
        comp_date_group.add(self.comp_date_row)

        # Completion date picker button
        self.pick_comp_date_btn = Gtk.Button()
        self.pick_comp_date_btn.set_icon_name("calendar-check-symbolic")
        self.pick_comp_date_btn.set_valign(Gtk.Align.CENTER)
        self.pick_comp_date_btn.add_css_class("flat")
        self.pick_comp_date_btn.connect("clicked", self._on_pick_comp_date_clicked)
        self.comp_date_row.add_suffix(self.pick_comp_date_btn)

        # Clear completion date button
        clear_comp_date_btn = Gtk.Button(label="Clear")
        clear_comp_date_btn.add_css_class("flat")
        clear_comp_date_btn.set_valign(Gtk.Align.CENTER)
        clear_comp_date_btn.connect("clicked", self._on_clear_comp_date_clicked)
        self.comp_date_row.add_suffix(clear_comp_date_btn)

        # Parent Selection group (Optional)
        parent_group = Adw.PreferencesGroup()
        parent_group.set_title("Dependency")
        content_box.append(parent_group)

        self.parent_row = Adw.ComboRow()
        self.parent_row.set_title("Parent Task")
        self.parent_row.set_subtitle("Optional: Select a task this one depends on")
        
        model = Gtk.StringList()
        model.append("None")
        
        selected_index = 0
        for i, (p_id, p_title) in enumerate(self._possible_parents):
            model.append(p_title)
            if p_id == self._parent_id:
                selected_index = i + 1
        
        self.parent_row.set_model(model)
        self.parent_row.set_selected(selected_index)
        parent_group.add(self.parent_row)

        # Reminder group
        reminder_group = Adw.PreferencesGroup()
        reminder_group.set_title("Reminder")
        content_box.append(reminder_group)

        self.recurrence_row = Adw.ComboRow()
        self.recurrence_row.set_title("Type")
        recurrence_model = Gtk.StringList()
        recurrence_options = ["None", "Daily", "Weekly", "Monthly"]
        for opt in recurrence_options:
            recurrence_model.append(opt)
        
        self.recurrence_row.set_model(recurrence_model)
        
        # Set selected recurrence
        initial_recurrence_idx = 0
        if self._recurrence.lower() in [o.lower() for o in recurrence_options]:
            initial_recurrence_idx = [o.lower() for o in recurrence_options].index(self._recurrence.lower())
        self.recurrence_row.set_selected(initial_recurrence_idx)
        self.recurrence_row.connect("notify::selected", self._on_recurrence_changed)
        reminder_group.add(self.recurrence_row)

        # Days of week for weekly recurrence
        self.days_row = Adw.ActionRow()
        self.days_row.set_title("Days of Week")
        self.days_row.set_visible(self._recurrence.lower() == "weekly")
        reminder_group.add(self.days_row)

        days_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        days_box.set_valign(Gtk.Align.CENTER)
        self.days_row.add_suffix(days_box)

        self.day_buttons = []
        day_labels = ["M", "T", "W", "T", "F", "S", "S"]
        active_days = self._recurrence_days.split(",") if self._recurrence_days else []
        
        for i, label in enumerate(day_labels):
            btn = Gtk.ToggleButton(label=label)
            btn.add_css_class("circular")
            if str(i) in active_days:
                btn.set_active(True)
            days_box.append(btn)
            self.day_buttons.append(btn)

    def _on_recurrence_changed(self, row: Adw.ComboRow, pspec) -> None:
        """Handle recurrence change."""
        selected_idx = row.get_selected()
        # Options: None, Daily, Weekly, Monthly
        # Weekly is index 2
        self.days_row.set_visible(selected_idx == 2)

    def _on_pick_date_clicked(self, button: Gtk.Button) -> None:
        """Open a calendar popover."""
        print("Task Pick Date clicked")
        self._popover = Gtk.Popover()
        self._popover.set_parent(button)
        self._popover.set_autohide(True)
        
        calendar = Gtk.Calendar()
        if self._chosen_date:
            try:
                dt = datetime.strptime(self._chosen_date, "%Y-%m-%d")
                gdt = GLib.DateTime.new_local(dt.year, dt.month, dt.day, 0, 0, 0)
                calendar.select_day(gdt)
                print(f"Task Calendar pre-selected: {self._chosen_date}")
            except Exception as e:
                print(f"Error setting task calendar date: {e}")
                
        calendar.connect("day-selected", self._on_day_selected, self._popover)
        self._popover.set_child(calendar)
        self._popover.popup()

    def _on_day_selected(self, calendar: Gtk.Calendar, popover: Gtk.Popover) -> None:
        """Handle date selection in calendar."""
        gdt = calendar.get_date()
        year = gdt.get_year()
        month = gdt.get_month()
        day = gdt.get_day_of_month()
        
        self._chosen_date = f"{year:04d}-{month:02d}-{day:02d}"
        print(f"Task Date selected: {self._chosen_date}")
        self.date_row.set_subtitle(self._chosen_date)
        popover.popdown()

    def _on_clear_date_clicked(self, button: Gtk.Button) -> None:
        """Clear the chosen date."""
        self._chosen_date = ""
        self.date_row.set_subtitle("No date set")

    def _on_pick_comp_date_clicked(self, button: Gtk.Button) -> None:
        """Open a calendar popover for completion date."""
        self._comp_popover = Gtk.Popover()
        self._comp_popover.set_parent(button)
        self._comp_popover.set_autohide(True)
        
        calendar = Gtk.Calendar()
        if self._chosen_completion_date:
            try:
                dt = datetime.strptime(self._chosen_completion_date, "%Y-%m-%d")
                gdt = GLib.DateTime.new_local(dt.year, dt.month, dt.day, 0, 0, 0)
                calendar.select_day(gdt)
            except: pass
                
        calendar.connect("day-selected", self._on_comp_day_selected, self._comp_popover)
        self._comp_popover.set_child(calendar)
        self._comp_popover.popup()

    def _on_comp_day_selected(self, calendar: Gtk.Calendar, popover: Gtk.Popover) -> None:
        """Handle completion date selection."""
        gdt = calendar.get_date()
        self._chosen_completion_date = f"{gdt.get_year():04d}-{gdt.get_month():02d}-{gdt.get_day_of_month():02d}"
        self.comp_date_row.set_subtitle(self._chosen_completion_date)
        popover.popdown()

    def _on_clear_comp_date_clicked(self, button: Gtk.Button) -> None:
        """Clear the completion date."""
        self._chosen_completion_date = ""
        self.comp_date_row.set_subtitle("Not completed")

    def _on_pick_time_clicked(self, button: Gtk.Button) -> None:
        """Open a time picker popover."""
        self._time_popover = Gtk.Popover()
        self._time_popover.set_parent(button)
        self._time_popover.set_autohide(True)

        # Time picker box
        time_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        time_box.set_margin_top(12)
        time_box.set_margin_bottom(12)
        time_box.set_margin_start(12)
        time_box.set_margin_end(12)

        # Hour spin button
        hour_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hour_label = Gtk.Label(label="Hour:")
        hour_label.set_size_request(40, -1)
        hour_adjustment = Gtk.Adjustment(value=0, lower=0, upper=23, step_increment=1)
        self.hour_spin = Gtk.SpinButton(adjustment=hour_adjustment)
        self.hour_spin.set_numeric(True)
        self.hour_spin.set_digits(0)
        hour_box.append(hour_label)
        hour_box.append(self.hour_spin)

        # Minute spin button
        minute_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        minute_label = Gtk.Label(label="Minute:")
        minute_label.set_size_request(40, -1)
        minute_adjustment = Gtk.Adjustment(value=0, lower=0, upper=59, step_increment=1)
        self.minute_spin = Gtk.SpinButton(adjustment=minute_adjustment)
        self.minute_spin.set_numeric(True)
        self.minute_spin.set_digits(0)
        minute_box.append(minute_label)
        minute_box.append(self.minute_spin)

        # Parse existing time if available
        if self._chosen_time:
            try:
                parts = self._chosen_time.split(":")
                self.hour_spin.set_value(int(parts[0]))
                self.minute_spin.set_value(int(parts[1]))
            except (ValueError, IndexError):
                pass

        time_box.append(hour_box)
        time_box.append(minute_box)

        # OK button
        ok_button = Gtk.Button(label="OK")
        ok_button.add_css_class("suggested-action")
        ok_button.connect("clicked", self._on_time_selected, self._time_popover)
        time_box.append(ok_button)

        self._time_popover.set_child(time_box)
        self._time_popover.popup()

    def _on_time_selected(self, button: Gtk.Button, popover: Gtk.Popover) -> None:
        """Handle time selection."""
        hour = int(self.hour_spin.get_value())
        minute = int(self.minute_spin.get_value())
        self._chosen_time = f"{hour:02d}:{minute:02d}"
        self.time_row.set_subtitle(self._chosen_time)
        popover.popdown()

    def _on_clear_time_clicked(self, button: Gtk.Button) -> None:
        """Clear the chosen time."""
        self._chosen_time = ""
        self.time_row.set_subtitle("No time set")

    def _on_save_clicked(self, button: Gtk.Button) -> None:
        """Handle save button click."""
        text = self.text_row.get_text().strip()
        end_date = self._chosen_date

        if not text:
            dialog = Adw.AlertDialog(
                heading="Missing Description",
                body="Please enter a description for the task."
            )
            dialog.add_response("ok", "OK")
            dialog.set_default_response("ok")
            dialog.present(self)
            return

        if not end_date:
            dialog = Adw.AlertDialog(
                heading="Missing End Date",
                body="Goals without an end date will remain Dreams"
            )
            dialog.add_response("ok", "OK")
            dialog.set_default_response("ok")
            dialog.present(self)
            return
        
        parent_idx = self.parent_row.get_selected()
        if parent_idx == 0 or parent_idx > len(self._possible_parents):
            parent_id = ""
        else:
            parent_id = self._possible_parents[parent_idx - 1][0]

        # Get recurrence info
        recurrence_idx = self.recurrence_row.get_selected()
        recurrence_options = ["none", "daily", "weekly", "monthly"]
        recurrence = recurrence_options[recurrence_idx]
        
        recurrence_days_list = []
        for i, btn in enumerate(self.day_buttons):
            if btn.get_active():
                recurrence_days_list.append(str(i))
        recurrence_days = ",".join(recurrence_days_list)

        self.emit("save", text, end_date, parent_id, self._chosen_time, self._chosen_completion_date, recurrence, recurrence_days)
        self.close()
