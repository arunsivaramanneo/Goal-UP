"""Yearly accomplishment slideshow for Goal UP."""

from collections import defaultdict
from datetime import date, datetime, timedelta

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk
import cairo


MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _parse_date(value: str):
    """Parse an ISO date or datetime value from stored goal data."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except (TypeError, ValueError):
        try:
            return datetime.strptime(value[:10], "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None


def build_yearly_report(goals: list[dict], year: int | None = None) -> dict:
    """Build completed accomplishments grouped by month for a calendar year."""
    year = year or date.today().year
    months = defaultdict(list)
    completed_goals = 0
    completed_tasks = 0
    started_items = 0

    for goal in goals:
        goal_title = goal.get("title", goal.get("text", "Untitled"))
        if goal.get("completed"):
            completed_goals += 1
        goal_date = _parse_date(goal.get("completion_date", ""))
        if goal_date and goal_date.year == year and goal.get("completed"):
            months[goal_date.month].append({
                "title": goal_title,
                "kind": "Goal completed",
                "date": goal_date,
                "color": goal.get("color"),
            })

        for note in goal.get("notes", []):
            nd = _parse_date(note.get("date", ""))
            ntext = (note.get("text") or "").strip()
            if nd and nd.year == year and ntext:
                months[nd.month].append({
                    "title": ntext,
                    "kind": f"Check-in note · {goal_title}",
                    "date": nd,
                    "color": goal.get("color"),
                })

        for task in goal.get("tasks", []):
            if task.get("completed"):
                completed_tasks += 1
            task_date = _parse_date(task.get("completion_date", ""))
            if task_date and task_date.year == year and task.get("completed"):
                months[task_date.month].append({
                    "title": task.get("text", "Untitled task"),
                    "kind": f"Task completed · {goal_title}",
                    "date": task_date,
                    "color": goal.get("color"),
                })

        created_date = _parse_date(goal.get("created_at", ""))
        if created_date and created_date.year == year:
            started_items += 1
            if not goal.get("completed") and not goal_date:
                months[created_date.month].append({
                    "title": goal_title,
                    "kind": "Goal started",
                    "date": created_date,
                    "color": goal.get("color"),
                })

    for entries in months.values():
        entries.sort(key=lambda item: item["date"])

    return {
        "year": year,
        "months": dict(months),
        "completed_goals": completed_goals,
        "completed_tasks": completed_tasks,
        "started_items": started_items,
    }


class YearlyReportDialog(Adw.Dialog):
    """A navigable and auto-playing year-in-review slideshow."""

    def __init__(self, goals: list[dict], year: int | None = None):
        super().__init__()
        self._report = build_yearly_report(goals, year)
        self._slide_index = 0
        self._play_source = None

        self.set_title("Year in Review")
        self.set_content_width(720)
        self.set_content_height(620)
        self.connect("closed", self._on_closed)

        toolbar = Adw.ToolbarView()
        self.set_child(toolbar)

        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(True)
        header.set_show_end_title_buttons(True)
        toolbar.add_top_bar(header)

        self._play_content = Adw.ButtonContent(
            icon_name="media-playback-start-symbolic",
            label="Play",
        )
        self._play_button = Gtk.ToggleButton()
        self._play_button.set_child(self._play_content)
        self._play_button.set_tooltip_text("Play slideshow automatically")
        self._play_button.connect("toggled", self._on_play_toggled)
        header.pack_end(self._play_button)

        self._slide_label = Gtk.Label()
        self._slide_label.add_css_class("dim-label")
        header.set_title_widget(self._slide_label)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        toolbar.set_content(main_box)

        slide_header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        slide_header.set_margin_top(20)
        slide_header.set_margin_bottom(12)
        slide_header.set_margin_start(28)
        slide_header.set_margin_end(28)
        main_box.append(slide_header)

        self._accent = Gtk.Label()
        self._accent.add_css_class("title-1")
        self._accent.set_halign(Gtk.Align.CENTER)
        slide_header.append(self._accent)

        self._headline = Gtk.Label()
        self._headline.add_css_class("title-2")
        self._headline.set_wrap(True)
        self._headline.set_justify(Gtk.Justification.CENTER)
        slide_header.append(self._headline)

        self._scrolled = Gtk.ScrolledWindow()
        self._scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._scrolled.set_vexpand(True)
        main_box.append(self._scrolled)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(580)
        clamp.set_tightening_threshold(420)
        self._scrolled.set_child(clamp)

        self._body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._body_box.set_margin_top(8)
        self._body_box.set_margin_bottom(24)
        self._body_box.set_margin_start(24)
        self._body_box.set_margin_end(24)
        clamp.set_child(self._body_box)

        self._details = Gtk.Label()
        self._details.add_css_class("body")
        self._details.add_css_class("dim-label")
        self._details.set_wrap(True)
        self._details.set_justify(Gtk.Justification.CENTER)
        self._body_box.append(self._details)

        self._entries_list = Gtk.ListBox()
        self._entries_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._entries_list.add_css_class("boxed-list")
        self._body_box.append(self._entries_list)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        controls.set_halign(Gtk.Align.CENTER)
        controls.set_margin_top(10)
        controls.set_margin_bottom(12)
        controls.set_margin_start(24)
        controls.set_margin_end(24)
        toolbar.add_bottom_bar(controls)

        previous = Gtk.Button()
        previous.set_child(
            Adw.ButtonContent(icon_name="go-previous-symbolic", label="Previous")
        )
        previous.connect("clicked", self._on_previous_clicked)
        controls.append(previous)

        next_button = Gtk.Button()
        next_button.set_child(
            Adw.ButtonContent(icon_name="go-next-symbolic", label="Next")
        )
        next_button.add_css_class("suggested-action")
        next_button.connect("clicked", self._on_next_clicked)
        controls.append(next_button)

        self._render_slide()

    def _slide_count(self) -> int:
        return 13

    def _clear_entries(self) -> None:
        child = self._entries_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self._entries_list.remove(child)
            child = nxt

    def _make_color_dot(self, color_str: str | None) -> Gtk.Widget:
        rgba = Gdk.RGBA()
        if color_str and rgba.parse(color_str):
            dot = Gtk.DrawingArea()
            dot.set_content_width(10)
            dot.set_content_height(10)
            dot.set_valign(Gtk.Align.CENTER)

            def _draw(_area, cr: cairo.Context, width: int, height: int, c=rgba) -> None:
                cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
                cr.arc(width / 2, height / 2, min(width, height) / 2, 0, 2 * 3.14159)
                cr.fill()

            dot.set_draw_func(_draw)
            return dot

        icon = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
        icon.add_css_class("success")
        icon.set_valign(Gtk.Align.CENTER)
        return icon

    def _render_slide(self) -> None:
        self._clear_entries()
        vadj = self._scrolled.get_vadjustment()
        if vadj is not None:
            vadj.set_value(0)

        year = self._report["year"]
        if self._slide_index == 0:
            goals = self._report["completed_goals"]
            tasks = self._report["completed_tasks"]
            started = self._report["started_items"]
            self._accent.set_text(str(year))
            self._headline.set_text("Your year in progress")
            self._slide_label.set_text("Overview")

            self._details.set_visible(False)
            self._entries_list.set_visible(True)
            self._body_box.set_valign(Gtk.Align.CENTER)

            stats = [
                ("Goals completed", str(goals), "emblem-ok-symbolic"),
                ("Tasks completed", str(tasks), "object-select-symbolic"),
                ("Goals started", str(started), "document-new-symbolic"),
            ]
            for label, count_str, icon_name in stats:
                row = Adw.ActionRow()
                row.set_title(label)
                icon = Gtk.Image.new_from_icon_name(icon_name)
                icon.set_valign(Gtk.Align.CENTER)
                row.add_prefix(icon)
                val_lbl = Gtk.Label(label=count_str)
                val_lbl.add_css_class("title-3")
                val_lbl.set_valign(Gtk.Align.CENTER)
                row.add_suffix(val_lbl)
                self._entries_list.append(row)
        else:
            month = self._slide_index
            entries = self._report["months"].get(month, [])
            self._accent.set_text(MONTH_NAMES[month - 1])
            self._slide_label.set_text(f"{month} / 12")
            if entries:
                self._headline.set_text(f"{len(entries)} accomplishment" + ("s" if len(entries) != 1 else ""))
                self._details.set_visible(False)
                self._entries_list.set_visible(True)
                self._body_box.set_valign(Gtk.Align.START)

                for item in entries:
                    row = Adw.ActionRow()
                    row.set_title(GLib.markup_escape_text(item["title"]))
                    row.set_title_lines(0)
                    row.set_subtitle(GLib.markup_escape_text(item["kind"]))
                    row.set_subtitle_lines(0)
                    row.add_prefix(self._make_color_dot(item.get("color")))

                    date_lbl = Gtk.Label(label=item["date"].strftime("%b %d"))
                    date_lbl.add_css_class("caption")
                    date_lbl.add_css_class("dim-label")
                    date_lbl.set_valign(Gtk.Align.CENTER)
                    row.add_suffix(date_lbl)

                    self._entries_list.append(row)
            else:
                self._headline.set_text("A quiet month")
                self._entries_list.set_visible(False)
                self._details.set_visible(True)
                self._details.set_text("No dated accomplishments recorded.")
                self._body_box.set_valign(Gtk.Align.CENTER)

    def _on_previous_clicked(self, button: Gtk.Button) -> None:
        self._slide_index = (self._slide_index - 1) % self._slide_count()
        self._render_slide()

    def _on_next_clicked(self, button: Gtk.Button) -> None:
        self._slide_index = (self._slide_index + 1) % self._slide_count()
        self._render_slide()

    def _on_play_toggled(self, button: Gtk.ToggleButton) -> None:
        if button.get_active():
            self._play_content.set_label("Pause")
            self._play_content.set_icon_name("media-playback-pause-symbolic")
            self._play_source = GLib.timeout_add_seconds(4, self._advance_slide)
        else:
            self._play_content.set_label("Play")
            self._play_content.set_icon_name("media-playback-start-symbolic")
            if self._play_source is not None:
                GLib.source_remove(self._play_source)
                self._play_source = None

    def _advance_slide(self) -> bool:
        self._slide_index = (self._slide_index + 1) % self._slide_count()
        self._render_slide()
        return True

    def _stop_autoplay(self) -> None:
        if self._play_source is not None:
            GLib.source_remove(self._play_source)
            self._play_source = None

    def _on_closed(self, dialog: Adw.Dialog) -> None:
        self._stop_autoplay()

    def close(self) -> None:
        self._stop_autoplay()
        super().close()


def build_weekly_review(goals: list[dict]) -> dict:
    """Summarize the last 7 days, overdue items, stalled goals, and next 7 days."""
    today = date.today()
    week_ago = today - timedelta(days=6)
    week_ahead = today + timedelta(days=7)
    stalled_cutoff = today - timedelta(days=14)

    wins = []
    overdue = []
    stalled = []
    upcoming = []
    checkins = []

    for goal in goals:
        g_id = goal.get("id", "")
        g_title = goal.get("title", goal.get("text", "Untitled"))
        g_completed = goal.get("completed", False)
        g_type = goal.get("goal_type", "checklist")
        tasks = goal.get("tasks", [])

        if g_completed:
            cd = _parse_date(goal.get("completion_date", ""))
            if cd and week_ago <= cd <= today:
                wins.append({"title": g_title, "kind": "Goal completed", "date": cd})
        else:
            ed = _parse_date(goal.get("end_date", ""))
            if ed:
                if ed < today:
                    overdue.append({
                        "item_kind": "goal",
                        "goal_id": g_id,
                        "task_id": "",
                        "title": g_title,
                        "subtitle": f"Goal · Due {ed.isoformat()}",
                        "days_overdue": (today - ed).days,
                    })
                elif ed <= week_ahead:
                    upcoming.append({"title": g_title, "kind": "Goal", "date": ed})

            if g_type == "checklist":
                if len(tasks) == 0:
                    stalled.append({"title": g_title, "reason": "Needs breakdown (0 tasks)"})
                else:
                    recent_dates = []
                    for t in tasks:
                        if t.get("completed"):
                            tcd = _parse_date(t.get("completion_date", ""))
                            if tcd:
                                recent_dates.append(tcd)
                        else:
                            tcr = _parse_date(t.get("created_at", ""))
                            if tcr:
                                recent_dates.append(tcr)
                    if not recent_dates:
                        gcr = _parse_date(goal.get("created_at", ""))
                        if gcr and gcr <= stalled_cutoff:
                            stalled.append({"title": g_title, "reason": "No task activity in 14+ days"})
                    elif max(recent_dates) <= stalled_cutoff:
                        stalled.append({"title": g_title, "reason": "No task activity in 14+ days"})

            # Check-in / momentum summary for active goals
            notes = goal.get("notes", [])
            note_dates = [d for d in (_parse_date(n.get("date", "")) for n in notes) if d is not None]
            if note_dates:
                latest = max(note_dates)
                days_ago = (today - latest).days
                unique_days = sorted(set(note_dates), reverse=True)
                streak = 0
                cursor = today if unique_days[0] == today else today - timedelta(days=1)
                for d in unique_days:
                    if d == cursor:
                        streak += 1
                        cursor -= timedelta(days=1)
                    elif d < cursor:
                        break
                if days_ago <= 0:
                    status = f"Checked in today ({streak}d streak)" if streak > 1 else "Checked in today"
                elif days_ago < 7:
                    status = f"Last check-in {days_ago}d ago ({len(notes)} total)"
                else:
                    status = f"Check-in due ({days_ago}d since last)"
                checkins.append({"title": g_title, "status": status, "due": days_ago >= 7})
            else:
                gcr = _parse_date(goal.get("created_at", ""))
                age_days = (today - gcr).days if gcr else 0
                if age_days >= 7:
                    checkins.append({"title": g_title, "status": "No check-ins logged yet", "due": True})

        for task in tasks:
            t_id = task.get("id", "")
            t_text = task.get("text", "Untitled task")
            if task.get("completed"):
                tcd = _parse_date(task.get("completion_date", ""))
                if tcd and week_ago <= tcd <= today:
                    wins.append({"title": t_text, "kind": f"Task · {g_title}", "date": tcd})
            else:
                ted = _parse_date(task.get("end_date", ""))
                if ted:
                    if ted < today:
                        overdue.append({
                            "item_kind": "task",
                            "goal_id": g_id,
                            "task_id": t_id,
                            "title": t_text,
                            "subtitle": f"{g_title} · Due {ted.isoformat()}",
                            "days_overdue": (today - ted).days,
                        })
                    elif ted <= week_ahead:
                        upcoming.append({"title": t_text, "kind": f"Task · {g_title}", "date": ted})

    wins.sort(key=lambda x: x["date"], reverse=True)
    overdue.sort(key=lambda x: x["days_overdue"], reverse=True)
    upcoming.sort(key=lambda x: x["date"])

    return {
        "wins": wins,
        "overdue": overdue,
        "stalled": stalled,
        "upcoming": upcoming,
        "checkins": checkins,
    }


class WeeklyReviewDialog(Adw.Dialog):
    """Guided weekly check-in dialog for wins, overdue rescheduling, and focus."""

    def __init__(self, goals: list[dict], on_reschedule=None):
        super().__init__()
        self._on_reschedule = on_reschedule
        self._review = build_weekly_review(goals)

        self.set_title("Weekly Review")
        self.set_content_width(620)
        self.set_content_height(600)

        toolbar = Adw.ToolbarView()
        self.set_child(toolbar)

        header = Adw.HeaderBar()
        toolbar.add_top_bar(header)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        toolbar.set_content(scrolled)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(560)
        scrolled.set_child(clamp)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        content.set_margin_top(20)
        content.set_margin_bottom(24)
        content.set_margin_start(16)
        content.set_margin_end(16)
        clamp.set_child(content)

        # 1. Wins this week
        wins_group = Adw.PreferencesGroup()
        wins = self._review["wins"]
        wins_group.set_title(f"This Week's Wins ({len(wins)})")
        wins_group.set_description("Completed goals and tasks in the last 7 days")
        content.append(wins_group)

        if not wins:
            r = Adw.ActionRow()
            r.set_title("No completions logged in the last 7 days")
            r.set_subtitle("Pick one small task below to build momentum today.")
            r.add_css_class("dim-label")
            wins_group.add(r)
        else:
            for item in wins[:10]:
                r = Adw.ActionRow()
                r.set_title(item["title"])
                r.set_subtitle(f"{item['kind']} · {item['date'].strftime('%a %b %d')}")
                ico = Gtk.Image.new_from_icon_name("emblem-ok-symbolic")
                ico.add_css_class("success")
                r.add_prefix(ico)
                wins_group.add(r)

        # 2. Overdue items with 1-click reschedule
        overdue_group = Adw.PreferencesGroup()
        overdue = self._review["overdue"]
        overdue_group.set_title(f"Overdue Items ({len(overdue)})")
        overdue_group.set_description("Reschedule cleanly instead of carrying guilt")
        content.append(overdue_group)

        if not overdue:
            r = Adw.ActionRow()
            r.set_title("Nothing overdue!")
            r.add_css_class("success")
            overdue_group.add(r)
        else:
            for item in overdue:
                r = Adw.ActionRow()
                r.set_title(item["title"])
                r.set_subtitle(f"{item['subtitle']} ({item['days_overdue']}d overdue)")

                btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                btn_box.set_valign(Gtk.Align.CENTER)
                for label, offset in [("Today", 0), ("Tomorrow", 1), ("+7d", 7)]:
                    b = Gtk.Button(label=label)
                    b.add_css_class("flat")
                    b.connect("clicked", self._handle_reschedule_click, item, offset, r, overdue_group)
                    btn_box.append(b)
                r.add_suffix(btn_box)
                overdue_group.add(r)

        # 3. Stalled / Needs Breakdown
        stalled_group = Adw.PreferencesGroup()
        stalled = self._review["stalled"]
        stalled_group.set_title(f"Needs Attention ({len(stalled)})")
        stalled_group.set_description("Goals without next actions or recent progress")
        content.append(stalled_group)

        if not stalled:
            r = Adw.ActionRow()
            r.set_title("All active goals have clear momentum")
            r.add_css_class("dim-label")
            stalled_group.add(r)
        else:
            for item in stalled:
                r = Adw.ActionRow()
                r.set_title(item["title"])
                r.set_subtitle(item["reason"])
                ico = Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
                ico.add_css_class("warning")
                r.add_prefix(ico)
                stalled_group.add(r)

        # 4. Check-ins & Momentum
        checkins_group = Adw.PreferencesGroup()
        checkins = self._review.get("checkins", [])
        checkins_group.set_title(f"Check-ins & Momentum ({len(checkins)})")
        checkins_group.set_description("Recent reflections and check-in streaks for active goals")
        content.append(checkins_group)

        if not checkins:
            r = Adw.ActionRow()
            r.set_title("No check-in activity to review yet")
            r.set_subtitle("Log check-ins from a goal's '...' menu or Edit Goal dialog.")
            r.add_css_class("dim-label")
            checkins_group.add(r)
        else:
            for item in checkins:
                r = Adw.ActionRow()
                r.set_title(item["title"])
                r.set_subtitle(item["status"])
                ico = Gtk.Image.new_from_icon_name(
                    "dialog-warning-symbolic" if item.get("due") else "accessories-text-editor-symbolic"
                )
                ico.add_css_class("warning" if item.get("due") else "success")
                r.add_prefix(ico)
                checkins_group.add(r)

        # 5. Upcoming Next 7 Days
        upcoming_group = Adw.PreferencesGroup()
        upcoming = self._review["upcoming"]
        upcoming_group.set_title(f"Next 7 Days ({len(upcoming)})")
        upcoming_group.set_description("Upcoming deadlines for the week ahead")
        content.append(upcoming_group)

        if not upcoming:
            r = Adw.ActionRow()
            r.set_title("No deadlines in the next 7 days")
            r.add_css_class("dim-label")
            upcoming_group.add(r)
        else:
            for item in upcoming[:12]:
                r = Adw.ActionRow()
                r.set_title(item["title"])
                r.set_subtitle(f"{item['kind']} · Due {item['date'].strftime('%a %b %d')}")
                upcoming_group.add(r)

    def _handle_reschedule_click(self, button: Gtk.Button, item: dict, offset: int, row: Adw.ActionRow, group: Adw.PreferencesGroup) -> None:
        new_date_str = (date.today() + timedelta(days=offset)).isoformat()
        if self._on_reschedule:
            self._on_reschedule(item["item_kind"], item["goal_id"], item["task_id"], new_date_str)
        group.remove(row)
