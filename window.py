"""Main window for the Goal UP application."""

import gi
import os

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Gdk, Gio, GLib, GObject

from goal_row import GoalRow
from edit_dialog import EditGoalDialog
from storage import get_data_path, load_tasks, save_tasks, export_to_ics, export_backup, import_backup, load_settings, save_settings, rollover_incomplete_goals, split_goal_for_next_year
from summary_widget import GoalPieChartsWidget, GoalTrendWidget, NotificationWidget, TimerWidget, CalendarWidget
from timeline_widget import TimelineWidget
from report_dialog import YearlyReportDialog, WeeklyReviewDialog
from notification_manager import NotificationManager
from datetime import datetime, date, timedelta
import random
import uuid


class MainWindow(Adw.ApplicationWindow):
    """Main application window."""

    _THEME_SCHEME_MAP = {
        "system": Adw.ColorScheme.DEFAULT,
        "light": Adw.ColorScheme.FORCE_LIGHT,
        "dark": Adw.ColorScheme.FORCE_DARK,
    }
    _THEME_ORDER = ("system", "light", "dark")
    _THEME_UI_MAP = {
        "system": ("emblem-system-symbolic", "Theme: System (click for Light)"),
        "light": ("display-brightness-symbolic", "Theme: Light (click for Dark)"),
        "dark": ("weather-clear-night-symbolic", "Theme: Dark (click for System)"),
    }

    def __init__(self, app: Adw.Application):
        super().__init__(application=app)

        # Load settings
        self.settings = load_settings()
        self.current_theme = self.settings.get("theme", "system")
        if self.current_theme not in self._THEME_SCHEME_MAP:
            self.current_theme = "system"
        self._theme_provider = None
        Adw.StyleManager.get_default().connect("notify::dark", self._on_system_dark_changed)
        
        self.set_title("Goal UP")
        self.set_default_size(1440, 960)
        
        # Set icon
        icon_theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        # Add the directory containing the script to the icon search path
        # This allows finding 'icon.png' if it's in the same directory as window.py
        current_dir = os.path.dirname(os.path.abspath(__file__))
        icon_theme.add_search_path(current_dir)

        icon_file = os.path.join(current_dir, "icon.png")
        if os.path.exists(icon_file):
            try:
                self.set_icon_from_file(icon_file)
            except Exception:
                # Fallback if file icon is unavailable
                self.set_icon_name("goal-up")
        else:
            self.set_icon_name("goal-up")

        if not icon_theme.has_icon("goal-up") and not os.path.exists(icon_file):
            # Final fallback to generic icon if bundle icon is unavailable
            self.set_icon_name("application-x-executable")

        # Main layout
        self.toast_overlay = Adw.ToastOverlay()
        self.set_content(self.toast_overlay)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.toast_overlay.set_child(main_box)

        # Header bar
        header = Adw.HeaderBar()
        main_box.append(header)

        # Left sidebar toggle button
        self.left_sidebar_btn = Gtk.ToggleButton()
        self.left_sidebar_btn.set_icon_name("sidebar-show-symbolic")
        self.left_sidebar_btn.set_tooltip_text("Toggle Timeline & Years Sidebar (F9)")
        self.left_sidebar_btn.set_active(True)
        header.pack_start(self.left_sidebar_btn)

        # Primary Menu
        menu_button = Gtk.MenuButton()
        menu_button.set_icon_name("open-menu-symbolic")
        header.pack_end(menu_button)

        menu_model = Gio.Menu()
        menu_button.set_menu_model(menu_model)

        # Year rollover, Shortcuts & About
        menu_model.append("Carry Over Incomplete Goals to Next Year", "win.rollover-next-year")
        menu_model.append("Keyboard Shortcuts", "win.shortcuts")
        menu_model.append("About Goal UP", "win.about")

        rollover_action = Gio.SimpleAction.new("rollover-next-year", None)
        rollover_action.connect("activate", self._on_rollover_next_year_clicked)
        self.add_action(rollover_action)

        shortcuts_action = Gio.SimpleAction.new("shortcuts", None)
        shortcuts_action.connect("activate", self._on_shortcuts_clicked)
        self.add_action(shortcuts_action)

        # About Action
        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about_clicked)
        self.add_action(about_action)

        # Data Menu
        data_menu = Gio.Menu()
        data_menu.append("Export to JSON (Backup)", "win.export-json")
        data_menu.append("Import from JSON (Restore)", "win.import-json")
        data_menu.append("Export to Calendar (ICS)", "win.export-ics")

        self.data_button = Gtk.MenuButton()
        self.data_button.set_icon_name("document-save-symbolic")
        self.data_button.set_tooltip_text("Data Management")
        self.data_button.set_menu_model(data_menu)
        header.pack_end(self.data_button)

        # Weekly review check-in
        self.weekly_review_button = Gtk.Button()
        self.weekly_review_button.set_icon_name("emblem-default-symbolic")
        self.weekly_review_button.set_tooltip_text("Weekly Review")
        self.weekly_review_button.connect("clicked", self._on_weekly_review_clicked)
        header.pack_end(self.weekly_review_button)

        # Yearly accomplishment slideshow
        self.report_button = Gtk.Button()
        self.report_button.set_icon_name("media-playback-start-symbolic")
        self.report_button.set_tooltip_text("View Year in Review")
        self.report_button.connect("clicked", self._on_report_clicked)
        header.pack_end(self.report_button)

        # Theme Toggle
        self.theme_button = Gtk.Button()
        self._update_theme_icon()
        self.theme_button.connect("clicked", self._on_theme_toggled)
        header.pack_end(self.theme_button)

        # Right sidebar toggle button
        self.right_sidebar_btn = Gtk.ToggleButton()
        self.right_sidebar_btn.set_icon_name("sidebar-show-right-symbolic")
        self.right_sidebar_btn.set_tooltip_text("Toggle Calendar & Alerts Sidebar (Ctrl+B)")
        self.right_sidebar_btn.set_active(False)
        header.pack_end(self.right_sidebar_btn)

        # Actions for the menu
        export_ics_action = Gio.SimpleAction.new("export-ics", None)
        export_ics_action.connect("activate", self._on_export_ics_clicked)
        self.add_action(export_ics_action)

        export_json_action = Gio.SimpleAction.new("export-json", None)
        export_json_action.connect("activate", self._on_export_json_clicked)
        self.add_action(export_json_action)

        import_json_action = Gio.SimpleAction.new("import-json", None)
        import_json_action.connect("activate", self._on_import_json_clicked)
        self.add_action(import_json_action)

        # Responsive split layout: Right OverlaySplitView -> Left OverlaySplitView -> Scrolled Center
        self.right_split = Adw.OverlaySplitView()
        self.right_split.set_sidebar_position(Gtk.PackType.END)
        self.right_split.set_min_sidebar_width(300)
        self.right_split.set_max_sidebar_width(370)
        self.right_split.set_vexpand(True)
        main_box.append(self.right_split)

        self.left_split = Adw.OverlaySplitView()
        self.left_split.set_sidebar_position(Gtk.PackType.START)
        self.left_split.set_min_sidebar_width(240)
        self.left_split.set_max_sidebar_width(310)
        self.right_split.set_content(self.left_split)

        self.left_sidebar_btn.bind_property(
            "active", self.left_split, "show-sidebar",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )
        self.right_sidebar_btn.bind_property(
            "active", self.right_split, "show-sidebar",
            GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
        )

        collapse_bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 1100sp"))
        collapse_bp.add_setter(self.left_split, "collapsed", True)
        collapse_bp.add_setter(self.right_split, "collapsed", True)
        self.add_breakpoint(collapse_bp)

        # Left Sidebar: Years + Timeline
        left_sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.left_split.set_sidebar(left_sidebar)

        self._selected_year = date.today().year
        self._year_rows = {}
        self._rebuilding_years = False

        year_hdr_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        year_hdr_box.set_margin_top(12)
        year_hdr_box.set_margin_bottom(4)
        year_hdr_box.set_margin_start(14)
        year_hdr_box.set_margin_end(10)

        year_hdr_lbl = Gtk.Label(label="Years")
        year_hdr_lbl.add_css_class("heading")
        year_hdr_lbl.set_halign(Gtk.Align.START)
        year_hdr_lbl.set_hexpand(True)
        year_hdr_box.append(year_hdr_lbl)

        left_sidebar.append(year_hdr_box)

        self.year_list = Gtk.ListBox()
        self.year_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.year_list.add_css_class("navigation-sidebar")
        self.year_list.connect("row-selected", self._on_year_selected)
        left_sidebar.append(self.year_list)

        year_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        year_sep.set_margin_top(6)
        year_sep.set_margin_bottom(4)
        left_sidebar.append(year_sep)

        # Timeline Sidebar
        self.timeline_widget = TimelineWidget()
        self.timeline_widget.set_vexpand(True)
        left_sidebar.append(self.timeline_widget)

        # Scrolled window for main content
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.left_split.set_content(scrolled)

        # Clamp for responsive width
        clamp = Adw.Clamp()
        clamp.set_maximum_size(740)
        clamp.set_tightening_threshold(400)
        scrolled.set_child(clamp)

        # Content box
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content_box.set_margin_top(12)
        content_box.set_margin_bottom(12)
        content_box.set_margin_start(12)
        content_box.set_margin_end(12)
        clamp.set_child(content_box)

        # Timer at the top
        self.timer_widget = TimerWidget()
        content_box.append(self.timer_widget)

        # Pie Charts
        self.pie_charts_widget = GoalPieChartsWidget()
        content_box.append(self.pie_charts_widget)

        # Entry section
        entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content_box.append(entry_box)

        self.goal_entry = Gtk.Entry()
        self.goal_entry.set_hexpand(True)
        self.goal_entry.set_placeholder_text("Add Goal")
        self.goal_entry.connect("activate", self._on_add_clicked)
        entry_box.append(self.goal_entry)

        self.color_button = Gtk.ColorButton()
        self.color_button.set_valign(Gtk.Align.CENTER)
        self._set_random_color()
        entry_box.append(self.color_button)

        add_button = Gtk.Button()
        add_button.set_icon_name("list-add-symbolic")
        add_button.add_css_class("suggested-action")
        add_button.connect("clicked", self._on_add_clicked)
        entry_box.append(add_button)

        # Search and Filter bar
        filter_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content_box.append(filter_bar)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search goals and tasks...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("search-changed", self._on_search_changed)
        filter_bar.append(self.search_entry)

        filter_pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        filter_pills.add_css_class("linked")
        filter_bar.append(filter_pills)

        self._active_filter = "all"
        self._filter_buttons = {}
        first_btn = None
        for key, label in [("all", "All"), ("active", "Active"), ("week", "This Week"), ("overdue", "Overdue"), ("archived", "Archived")]:
            btn = Gtk.ToggleButton(label=label)
            if first_btn is None:
                first_btn = btn
                btn.set_active(True)
            else:
                btn.set_group(first_btn)
            btn.connect("toggled", self._on_filter_toggled, key)
            filter_pills.append(btn)
            self._filter_buttons[key] = btn

        # Category & Priority filter bar
        sub_filter_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content_box.append(sub_filter_bar)

        cat_lbl = Gtk.Label(label="Category:")
        cat_lbl.add_css_class("caption")
        cat_lbl.add_css_class("dim-label")
        sub_filter_bar.append(cat_lbl)

        self._active_category = None
        self._category_values = [None]
        self._rebuilding_categories = False
        self._category_model = Gtk.StringList()
        self._category_model.append("All Categories")
        self.category_dropdown = Gtk.DropDown(model=self._category_model)
        self.category_dropdown.set_hexpand(True)
        self.category_dropdown.connect("notify::selected", self._on_category_filter_changed)
        sub_filter_bar.append(self.category_dropdown)

        prio_lbl = Gtk.Label(label="Priority:")
        prio_lbl.add_css_class("caption")
        prio_lbl.add_css_class("dim-label")
        sub_filter_bar.append(prio_lbl)

        self._active_priority = None
        self._priority_values = [None, "high", "medium", "low"]
        prio_model = Gtk.StringList()
        for label in ("All Priorities", "High", "Medium", "Low"):
            prio_model.append(label)
        self.priority_dropdown = Gtk.DropDown(model=prio_model)
        self.priority_dropdown.connect("notify::selected", self._on_priority_filter_changed)
        sub_filter_bar.append(self.priority_dropdown)

        # Goals list in a preferences group
        self.goals_group = Adw.PreferencesGroup()
        self.goals_group.set_title("Goals")
        content_box.append(self.goals_group)

        # Goal list box
        self.goal_list = Gtk.ListBox()
        self.goal_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.goal_list.add_css_class("boxed-list")
        self.goals_group.add(self.goal_list)

        # Empty state label
        self.empty_label = Gtk.Label(label="No goals yet. Add one above!")
        self.empty_label.add_css_class("dim-label")
        self.empty_label.set_margin_top(24)
        self.empty_label.set_margin_bottom(24)
        content_box.append(self.empty_label)

        # Filter empty state label
        self.filter_empty_label = Gtk.Label(label="No goals match the current search or filter.")
        self.filter_empty_label.add_css_class("dim-label")
        self.filter_empty_label.set_margin_top(16)
        self.filter_empty_label.set_margin_bottom(16)
        self.filter_empty_label.set_visible(False)
        content_box.append(self.filter_empty_label)

        # Summary Trend Widget below goals
        self.summary_widget = GoalTrendWidget()
        content_box.append(self.summary_widget)

        # Right sidebar as scrollable content
        right_scrolled = Gtk.ScrolledWindow()
        right_scrolled.set_vexpand(True)
        right_scrolled.set_hexpand(False)
        right_scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.right_split.set_sidebar(right_scrolled)

        # Right sidebar box
        right_sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right_sidebar_box.set_margin_top(12)
        right_sidebar_box.set_margin_bottom(12)
        right_sidebar_box.set_margin_start(12)
        right_sidebar_box.set_margin_end(12)
        right_scrolled.set_child(right_sidebar_box)

        # Calendar Widget
        self.calendar_widget = CalendarWidget()
        right_sidebar_box.append(self.calendar_widget)

        # Notification Widget as right sidebar
        self.notification_widget = NotificationWidget()
        right_sidebar_box.append(self.notification_widget)

        # Trend widget no longer needed
        self.trend_widget = None

        # Undo state & external file sync tracking
        self._undo_stack = []
        self._last_loaded_mtime = self._get_tasks_mtime()

        # Load existing goals
        self._last_checked_year = date.today().year
        self._load_goals()
        self._update_empty_state()
        self._update_summary()

        # Setup keyboard shortcuts
        self._setup_shortcuts()

        # Reload if tasks.json changed externally (e.g. from GNOME Shell extension)
        self.connect("notify::is-active", self._on_window_active_changed)

        # Periodically check if the calendar year turned while app stayed open
        self._year_check_source = GLib.timeout_add_seconds(3600, self._check_year_rollover)
        self.connect("destroy", self._on_window_destroy)

        # Initialize notifications
        self.notification_manager = NotificationManager(app)
        self._check_and_notify()

        # Apply initial theme
        self._apply_theme(self.current_theme)

    def _sync_theme_css(self, style_manager: Adw.StyleManager) -> None:
        """Apply or remove custom CSS based on the active dark/light state."""
        display = Gdk.Display.get_default()
        if display is None:
            return

        if self._theme_provider is not None:
            Gtk.StyleContext.remove_provider_for_display(display, self._theme_provider)
            self._theme_provider = None

        css_file = "gtk_dark.css" if style_manager.get_dark() else "gtk_light.css"
        current_dir = os.path.dirname(os.path.abspath(__file__))
        css_path = os.path.join(current_dir, css_file)

        if os.path.exists(css_path):
            provider = Gtk.CssProvider()
            provider.load_from_path(css_path)
            Gtk.StyleContext.add_provider_for_display(
                display,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
            self._theme_provider = provider

    def _on_system_dark_changed(self, style_manager: Adw.StyleManager, _pspec) -> None:
        """Update CSS when the system dark preference changes in system mode."""
        if self.current_theme == "system":
            self._sync_theme_css(style_manager)

    def _apply_theme(self, theme: str) -> None:
        """Apply the specified theme ('system', 'light', or 'dark')."""
        if theme not in self._THEME_SCHEME_MAP:
            theme = "system"

        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(self._THEME_SCHEME_MAP[theme])
        self._sync_theme_css(style_manager)

        self.current_theme = theme
        self.settings["theme"] = theme
        save_settings(self.settings)
        self._update_theme_icon()

    def _update_theme_icon(self) -> None:
        """Update the theme button icon and tooltip based on current theme."""
        icon_name, tooltip = self._THEME_UI_MAP.get(
            self.current_theme, self._THEME_UI_MAP["system"]
        )
        self.theme_button.set_icon_name(icon_name)
        self.theme_button.set_tooltip_text(tooltip)

    def _on_theme_toggled(self, button: Gtk.Button) -> None:
        """Cycle theme between system, light, and dark."""
        idx = self._THEME_ORDER.index(self.current_theme) if self.current_theme in self._THEME_ORDER else 0
        new_theme = self._THEME_ORDER[(idx + 1) % len(self._THEME_ORDER)]
        self._apply_theme(new_theme)

    def _check_and_notify(self) -> None:
        """Check for events due today and notify."""
        goals = self._get_goals_data()
        self.notification_manager.check_upcoming_events(goals)

    def _get_tasks_mtime(self) -> float:
        try:
            return get_data_path().stat().st_mtime
        except OSError:
            return 0.0

    def _on_window_active_changed(self, _win, _pspec) -> None:
        """Reload goals if tasks.json was updated externally (e.g. from GNOME Shell extension)."""
        if not self.is_active():
            return
        mtime = self._get_tasks_mtime()
        if mtime > getattr(self, "_last_loaded_mtime", 0.0):
            self._load_goals()
            self._update_empty_state()
            self._update_summary()

    def _setup_shortcuts(self) -> None:
        """Register global keyboard shortcuts on the main window."""
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.MANAGED)
        self.add_controller(controller)

        def add_shortcut(accel: str, callback) -> None:
            trigger = Gtk.ShortcutTrigger.parse_string(accel)
            action = Gtk.CallbackAction.new(lambda _w, _args, fn=callback: (fn(), True)[1])
            controller.add_shortcut(Gtk.Shortcut.new(trigger, action))

        add_shortcut("<Ctrl>n", lambda: self.goal_entry.grab_focus())
        add_shortcut("<Ctrl><Shift>n", self._open_blank_goal_dialog)
        add_shortcut("<Ctrl>f", lambda: self.search_entry.grab_focus())
        add_shortcut("<Ctrl>r", lambda: self._on_weekly_review_clicked(None))
        add_shortcut("<Ctrl><Shift>r", lambda: self._on_weekly_review_clicked(None))
        add_shortcut("<Ctrl>y", lambda: self._on_report_clicked(None))
        add_shortcut("<Ctrl>z", self._undo_last_delete)
        add_shortcut("Escape", self._clear_active_filters)
        add_shortcut("F9", lambda: self.left_sidebar_btn.set_active(not self.left_sidebar_btn.get_active()))
        add_shortcut("<Ctrl>b", lambda: self.right_sidebar_btn.set_active(not self.right_sidebar_btn.get_active()))
        add_shortcut("<Ctrl>question", lambda: self._on_shortcuts_clicked(None, None))

    def _clear_active_filters(self) -> None:
        """Reset active search query, status pill, category, and priority filters."""
        if hasattr(self, "search_entry") and self.search_entry.get_text():
            self.search_entry.set_text("")
        if hasattr(self, "_filter_buttons") and "all" in self._filter_buttons:
            self._filter_buttons["all"].set_active(True)
        if hasattr(self, "category_dropdown") and self.category_dropdown.get_selected() != 0:
            self.category_dropdown.set_selected(0)
        if hasattr(self, "priority_dropdown") and self.priority_dropdown.get_selected() != 0:
            self.priority_dropdown.set_selected(0)

    def _open_blank_goal_dialog(self) -> None:
        current_color = self.color_button.get_rgba().to_string()
        default_year = getattr(self, "_selected_year", None) or date.today().year
        dialog = EditGoalDialog("", color=current_color, target_year=default_year, is_new=True)
        dialog.connect("save", self._on_new_goal_save)
        dialog.present(self)

    def _on_shortcuts_clicked(self, action, parameter) -> None:
        """Show keyboard shortcuts reference dialog."""
        shortcuts = [
            ("Ctrl + N", "Focus Add Goal entry"),
            ("Ctrl + Shift + N", "Open New Goal dialog (with templates)"),
            ("Ctrl + F", "Focus Search box"),
            ("Esc", "Clear active search and filters"),
            ("Ctrl + R / Ctrl + Shift + R", "Open Weekly Review"),
            ("Ctrl + Y", "Open Year in Review"),
            ("Ctrl + Z", "Undo last deleted goal or task"),
            ("F9", "Toggle Left Sidebar (Years &amp; Timeline)"),
            ("Ctrl + B", "Toggle Right Sidebar (Calendar &amp; Alerts)"),
        ]
        dialog = Adw.Dialog()
        dialog.set_title("Keyboard Shortcuts")
        dialog.set_content_width(420)
        dialog.set_content_height(420)

        toolbar = Adw.ToolbarView()
        dialog.set_child(toolbar)
        toolbar.add_top_bar(Adw.HeaderBar())

        group = Adw.PreferencesGroup()
        group.set_margin_top(16)
        group.set_margin_bottom(16)
        group.set_margin_start(16)
        group.set_margin_end(16)
        for keys, desc in shortcuts:
            row = Adw.ActionRow()
            row.set_title(desc)
            lbl = Gtk.Label(label=keys)
            lbl.add_css_class("dim-label")
            lbl.add_css_class("caption")
            lbl.set_valign(Gtk.Align.CENTER)
            row.add_suffix(lbl)
            group.add(row)
        toolbar.set_content(group)
        dialog.present(self)

    def _on_category_filter_changed(self, dropdown: Gtk.DropDown, _pspec) -> None:
        if getattr(self, "_rebuilding_categories", False):
            return
        idx = dropdown.get_selected()
        if 0 <= idx < len(self._category_values):
            self._active_category = self._category_values[idx]
        else:
            self._active_category = None
        self._apply_filters()

    def _on_priority_filter_changed(self, dropdown: Gtk.DropDown, _pspec) -> None:
        idx = dropdown.get_selected()
        if 0 <= idx < len(self._priority_values):
            self._active_priority = self._priority_values[idx]
        else:
            self._active_priority = None
        self._apply_filters()

    def _rebuild_category_filter(self, goals: list) -> None:
        if not hasattr(self, "category_dropdown"):
            return
        self._rebuilding_categories = True
        try:
            cats = sorted({(g.get("category") or "").strip() for g in goals if (g.get("category") or "").strip()})
            model = Gtk.StringList()
            model.append("All Categories")
            values = [None]
            selected_idx = 0
            for cat in cats:
                model.append(cat)
                values.append(cat)
                if self._active_category == cat:
                    selected_idx = len(values) - 1
            if self._active_category and selected_idx == 0:
                self._active_category = None
            self._category_values = values
            self.category_dropdown.set_model(model)
            self.category_dropdown.set_selected(selected_idx)
        finally:
            self._rebuilding_categories = False

    def _on_window_destroy(self, *_args) -> None:
        """Clean up periodic timers on window close."""
        if getattr(self, "_year_check_source", None) is not None:
            GLib.source_remove(self._year_check_source)
            self._year_check_source = None

    def _check_year_rollover(self) -> bool:
        """Automatically roll over incomplete goals if the calendar year changed."""
        today_year = date.today().year
        if today_year > self._last_checked_year:
            self._last_checked_year = today_year
            self._selected_year = today_year
            self._load_goals()
            self._update_empty_state()
            self._update_summary()
        return True

    def _on_rollover_next_year_clicked(self, action: Gio.SimpleAction, parameter: GLib.Variant = None) -> None:
        """Prompt to carry over incomplete goals from the current year to next year."""
        curr_year = date.today().year
        next_year = curr_year + 1
        goals = self._get_goals_data()
        eligible = [
            g for g in goals
            if not g.get("completed", False)
            and not g.get("moved_to_year")
            and (g.get("target_year") or curr_year) <= curr_year
        ]

        if not eligible:
            dialog = Adw.AlertDialog(
                heading="Nothing to Carry Over",
                body=f"All goals for {curr_year} are already completed or scheduled in a future year."
            )
            dialog.add_response("ok", "OK")
            dialog.set_default_response("ok")
            dialog.present(self)
            return

        count = len(eligible)
        noun = "goal" if count == 1 else "goals"
        dialog = Adw.AlertDialog(
            heading=f"Carry Over to {next_year}?",
            body=f"Move {count} incomplete {noun} (and pending tasks) into {next_year}? Completed tasks will stay in {curr_year}."
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("carry", f"Move to {next_year}")
        dialog.set_response_appearance("carry", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("carry")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_rollover_confirmed, next_year)
        dialog.present(self)

    def _on_rollover_confirmed(self, dialog: Adw.AlertDialog, response: str, next_year: int) -> None:
        if response != "carry":
            return
        goals = self._get_goals_data()
        goals, rolled_count = rollover_incomplete_goals(goals, target_year=next_year)
        if rolled_count > 0:
            save_tasks(goals)
            self._selected_year = next_year
            self._load_goals()
            self._update_empty_state()
            self._update_summary()
            noun = "goal" if rolled_count == 1 else "goals"
            self.toast_overlay.add_toast(
                Adw.Toast.new(f"Carried over {rolled_count} incomplete {noun} to {next_year}")
            )

    def _on_about_clicked(self, action: Gio.SimpleAction, parameter: GLib.Variant = None) -> None:
        """Show the About dialog."""
        about = Adw.AboutWindow()
        about.set_application_name("Goal UP")
        about.set_developer_name("Arun Sivaraman")
        about.set_version("1.0")
        about.set_copyright("© 2026 Arun Sivaraman")
        about.set_website("https://github.com/arunsivaramanneo/Goal-UP")
        about.set_issue_url("https://github.com/arunsivaramanneo/Goal-UP/issues")
        about.set_license_type(Gtk.License.MIT_X11)
        about.set_application_icon("goal-up")
        about.set_transient_for(self)
        about.present()

    def _on_report_clicked(self, button: Gtk.Button) -> None:
        """Show a slideshow of this year's accomplishments."""
        sel_year = getattr(self, "_selected_year", None) or date.today().year
        report = YearlyReportDialog(self._get_goals_data(), year=sel_year)
        report.present(self)

    def _on_weekly_review_clicked(self, button: Gtk.Button) -> None:
        """Show the guided weekly review dialog."""
        dialog = WeeklyReviewDialog(self._get_goals_data(), on_reschedule=self._on_review_reschedule)
        dialog.present(self)

    def _on_review_reschedule(self, item_kind: str, goal_id: str, task_id: str, new_date_str: str) -> None:
        """Apply a 1-click reschedule from the Weekly Review dialog."""
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow) and row.id == goal_id:
                if item_kind == "goal":
                    row._on_quick_reschedule(new_date_str)
                elif item_kind == "task":
                    for sub in row._subtask_rows:
                        if sub.id == task_id:
                            sub._on_quick_reschedule(new_date_str)
                            break
                break
            row = row.get_next_sibling()
        self._reorder_goals()
        self._apply_filters()

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self._apply_filters()

    def _on_filter_toggled(self, button: Gtk.ToggleButton, key: str) -> None:
        if button.get_active():
            self._active_filter = key
            self._apply_filters()

    def _on_year_selected(self, listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if getattr(self, "_rebuilding_years", False) or row is None:
            return
        year = getattr(row, "_year_value", None)
        self._selected_year = year
        if year is None:
            self.goals_group.set_title("Goals · All Years")
        else:
            self.goals_group.set_title(f"Goals · {year}")
        self._apply_filters()
        self._update_summary()

    def _rebuild_year_sidebar(self, goals: list) -> None:
        """Populate the Years list in the left sidebar with current year, next year, and any goal years."""
        if not hasattr(self, "year_list"):
            return
        self._rebuilding_years = True
        try:
            child = self.year_list.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.year_list.remove(child)
                child = nxt

            curr_year = date.today().year
            next_year = curr_year + 1
            counts = {}
            years_set = {curr_year, next_year}
            for g in goals:
                y = g.get("target_year") or curr_year
                try:
                    y = int(y)
                except (TypeError, ValueError):
                    y = curr_year
                years_set.add(y)
                counts[y] = counts.get(y, 0) + 1

            sorted_years = sorted(years_set)
            row_to_select = None

            for y in sorted_years:
                row = Gtk.ListBoxRow()
                row._year_value = y
                hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                hbox.set_margin_top(4)
                hbox.set_margin_bottom(4)
                hbox.set_margin_start(6)
                hbox.set_margin_end(6)

                suffix = ""
                if y == curr_year:
                    suffix = " (Current)"
                elif y == next_year:
                    suffix = " (Next Year)"

                lbl = Gtk.Label(label=f"{y}{suffix}")
                lbl.set_halign(Gtk.Align.START)
                lbl.set_hexpand(True)
                hbox.append(lbl)

                cnt_lbl = Gtk.Label(label=str(counts.get(y, 0)))
                cnt_lbl.add_css_class("caption")
                cnt_lbl.add_css_class("dim-label")
                hbox.append(cnt_lbl)

                row.set_child(hbox)
                self.year_list.append(row)
                if self._selected_year == y:
                    row_to_select = row

            all_row = Gtk.ListBoxRow()
            all_row._year_value = None
            all_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            all_box.set_margin_top(4)
            all_box.set_margin_bottom(4)
            all_box.set_margin_start(6)
            all_box.set_margin_end(6)
            all_lbl = Gtk.Label(label="All Years")
            all_lbl.set_halign(Gtk.Align.START)
            all_lbl.set_hexpand(True)
            all_box.append(all_lbl)
            all_cnt = Gtk.Label(label=str(len(goals)))
            all_cnt.add_css_class("caption")
            all_cnt.add_css_class("dim-label")
            all_box.append(all_cnt)
            all_row.set_child(all_box)
            self.year_list.append(all_row)
            if self._selected_year is None:
                row_to_select = all_row

            if row_to_select is not None:
                self.year_list.select_row(row_to_select)
        finally:
            self._rebuilding_years = False

    def _apply_filters(self) -> None:
        """Filter visible GoalRows by selected year, search query, category, priority, and status pill."""
        query = self.search_entry.get_text().strip().lower() if hasattr(self, "search_entry") else ""
        mode = getattr(self, "_active_filter", "all")
        sel_year = getattr(self, "_selected_year", None)
        sel_cat = getattr(self, "_active_category", None)
        sel_prio = getattr(self, "_active_priority", None)
        today = date.today()
        today_str = today.isoformat()
        week_end_str = (today + timedelta(days=7)).isoformat()
        self._update_dependency_badges()

        total_rows = 0
        visible_rows = 0
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow):
                total_rows += 1
                matches_year = (sel_year is None) or (row.target_year == sel_year)
                matches_cat = (sel_cat is None) or (row.category == sel_cat)
                matches_prio = (sel_prio is None) or (row.priority == sel_prio)
                matches_mode = True
                if mode == "active":
                    matches_mode = not row.completed
                elif mode == "archived":
                    matches_mode = row.completed
                elif mode == "week":
                    is_goal_week = (not row.completed) and bool(row.end_date) and (today_str <= row.end_date <= week_end_str)
                    has_week_task = any(
                        (not t.get("completed")) and bool(t.get("end_date")) and (today_str <= t["end_date"] <= week_end_str)
                        for t in row.get_tasks()
                    )
                    matches_mode = is_goal_week or has_week_task
                elif mode == "overdue":
                    is_goal_overdue = (not row.completed) and bool(row.end_date) and row.end_date < today_str
                    has_overdue_task = any(
                        (not t.get("completed")) and bool(t.get("end_date")) and t["end_date"] < today_str
                        for t in row.get_tasks()
                    )
                    matches_mode = is_goal_overdue or has_overdue_task

                matches_query = True
                if query:
                    in_goal = (
                        query in row.goal_title.lower()
                        or query in row.description.lower()
                        or query in row.category.lower()
                    )
                    in_tasks = any(query in t.get("text", "").lower() for t in row.get_tasks())
                    matches_query = in_goal or in_tasks

                show = matches_year and matches_cat and matches_prio and matches_mode and matches_query
                row.set_visible(show)
                if show:
                    visible_rows += 1
            row = row.get_next_sibling()

        if hasattr(self, "filter_empty_label"):
            self.filter_empty_label.set_visible(total_rows > 0 and visible_rows == 0)

    def _on_export_ics_clicked(self, action: Gio.SimpleAction, parameter: GLib.Variant = None) -> None:
        """Handle export to ICS button click."""
        dialog = Gtk.FileDialog(title="Export to Calendar")
        dialog.set_initial_name("goals.ics")
        
        filter_ics = Gtk.FileFilter()
        filter_ics.set_name("iCalendar files")
        filter_ics.add_mime_type("text/calendar")
        filter_ics.add_suffix("ics")
        
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filter_ics)
        dialog.set_filters(filters)

        dialog.save(self, None, self._on_export_ics_file_selected)

    def _on_export_ics_file_selected(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        """Handle file selection for ICS export."""
        try:
            file = dialog.save_finish(result)
            if file:
                path = file.get_path()
                goals = self._get_goals_data()
                if export_to_ics(goals, path):
                    notification = Gio.Notification.new("Export Successful")
                    notification.set_body(f"Calendar exported to {os.path.basename(path)}")
                    self.get_application().send_notification("export", notification)
                else:
                    print("Failed to export ICS")
        except Exception as e:
            print(f"Export error: {e}")

    def _on_export_json_clicked(self, action: Gio.SimpleAction, parameter: GLib.Variant = None) -> None:
        """Handle export to JSON button click."""
        dialog = Gtk.FileDialog(title="Export Backup (JSON)")
        dialog.set_initial_name("goals_backup.json")
        
        filter_json = Gtk.FileFilter()
        filter_json.set_name("JSON files")
        filter_json.add_mime_type("application/json")
        filter_json.add_suffix("json")
        
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filter_json)
        dialog.set_filters(filters)

        dialog.save(self, None, self._on_export_json_file_selected)

    def _on_export_json_file_selected(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        """Handle file selection for JSON export."""
        try:
            file = dialog.save_finish(result)
            if file:
                path = file.get_path()
                goals = self._get_goals_data()
                if export_backup(goals, path):
                    notification = Gio.Notification.new("Backup Successful")
                    notification.set_body(f"Backup saved to {os.path.basename(path)}")
                    self.get_application().send_notification("export", notification)
                else:
                    print("Failed to export backup")
        except Exception as e:
            print(f"Export error: {e}")

    def _on_import_json_clicked(self, action: Gio.SimpleAction, parameter: GLib.Variant = None) -> None:
        """Handle import from JSON button click."""
        dialog = Gtk.FileDialog(title="Import Backup (JSON)")
        
        filter_json = Gtk.FileFilter()
        filter_json.set_name("JSON files")
        filter_json.add_mime_type("application/json")
        filter_json.add_suffix("json")
        
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filter_json)
        dialog.set_filters(filters)

        dialog.open(self, None, self._on_import_json_file_selected)

    def _on_import_json_file_selected(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
        """Handle file selection for JSON import."""
        try:
            file = dialog.open_finish(result)
            if file:
                path = file.get_path()
                tasks = import_backup(path)
                if tasks is not None:
                    # Confirm with user before overwriting? 
                    # For now just import and save.
                    save_tasks(tasks)
                    self._load_goals()
                    self._update_empty_state()
                    self._update_summary()
                    
                    notification = Gio.Notification.new("Import Successful")
                    notification.set_body(f"Imported {len(tasks)} goals from backup")
                    self.get_application().send_notification("import", notification)
                else:
                    print("Failed to import backup")
        except Exception as e:
            print(f"Import error: {e}")


        
    def _get_goals_data(self) -> list:
        """Get all goals and tasks as a list of dictionaries."""
        goals = []
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow):
                goals.append({
                    "id": row.id,
                    "parent_id": row.parent_id,
                    "title": row.goal_title,
                    "description": row.description,
                    "completed": row.completed,
                    "tasks": row.get_tasks(),
                    "created_at": row.created_at,
                    "end_date": row.end_date,
                    "completion_date": getattr(row, "_completion_date", ""),
                    "color": row.color,
                    "recurrence": row.recurrence,
                    "recurrence_days": row.recurrence_days,
                    "goal_type": row.goal_type,
                    "current_value": row.current_value,
                    "target_value": row.target_value,
                    "unit": row.unit,
                    "target_year": row.target_year,
                    "rolled_over_from": row.rolled_over_from,
                    "moved_to_year": row.moved_to_year,
                    "priority": row.priority,
                    "category": row.category,
                    "notes": row.notes
                })
            row = row.get_next_sibling()
        return goals

    def _on_add_clicked(self, widget: Gtk.Widget) -> None:
        """Handle add button click or entry activation."""
        text = self.goal_entry.get_text().strip()
        if not text and not isinstance(widget, Gtk.Button):
            return

        current_color = self.color_button.get_rgba().to_string()
        default_year = getattr(self, "_selected_year", None) or date.today().year
        dialog = EditGoalDialog(text, color=current_color, target_year=default_year, is_new=True)
        dialog.connect("save", self._on_new_goal_save)
        dialog.present(self)

    def _on_new_goal_save(self, dialog: EditGoalDialog, title: str, description: str, end_date: str, parent_id: str, color: str, end_time: str, completion_date: str, goal_type: str, current_value: float, target_value: float, unit: str, target_year: int) -> None:
        """Add a goal created through the quick-add field."""
        starter_tasks = [
            {"text": t_text, "completed": False, "end_date": end_date}
            for t_text in getattr(dialog, "template_tasks", [])
        ]
        self._add_goal(
            title, description, bool(completion_date), starter_tasks, None,
            end_date=end_date, parent_id=parent_id, color=color, end_time=end_time,
            recurrence="none", recurrence_days="", goal_type=goal_type,
            current_value=current_value, target_value=target_value, unit=unit,
            target_year=target_year, priority=dialog.priority, category=dialog.category,
            notes=dialog.notes
        )
        if completion_date:
            last = self.goal_list.get_last_child()
            if isinstance(last, GoalRow):
                last._completion_date = completion_date
                last._update_days_remaining()
        self.goal_entry.set_text("")
        self._set_random_color()
        self._reorder_goals()
        self._apply_filters()
        self._save_goals()
        self._update_empty_state()

    def _set_random_color(self) -> None:
        """Set a random color for the color button."""
        rgba = Gdk.RGBA()
        rgba.red = random.random()
        rgba.green = random.random()
        rgba.blue = random.random()
        rgba.alpha = 1.0
        self.color_button.set_rgba(rgba)

    def _add_goal(self, title: str, description: str, completed: bool, tasks: list, created_at: str = None, end_date: str = "", id: str = None, parent_id: str = "", depth: int = 0, color: str = None, end_time: str = "", recurrence: str = "none", recurrence_days: str = "", goal_type: str = "checklist", current_value: float = 0.0, target_value: float = 10.0, unit: str = "", target_year: int = None, rolled_over_from: int = None, priority: str = "medium", category: str = "", notes: list = None, moved_to_year: int = None) -> None:
        """Add a new goal to the list."""
        row = GoalRow(title, description, completed, tasks, created_at, end_date, id, parent_id, depth, color=color, end_time=end_time, recurrence=recurrence, recurrence_days=recurrence_days, goal_type=goal_type, current_value=current_value, target_value=target_value, unit=unit, target_year=target_year, rolled_over_from=rolled_over_from, moved_to_year=moved_to_year, priority=priority, category=category, notes=notes)
        row.connect("goal-changed", self._on_goal_changed)
        row.connect("goal-deleted", self._on_goal_deleted)
        row.connect("subtask-deleted", self._on_subtask_deleted)
        row.connect("edit-requested", self._on_edit_requested)
        row.connect("duplicate-requested", self._on_duplicate_goal)
        row.connect("move-next-year-requested", self._on_move_goal_next_year)
        row.connect("reminder-set", self._on_reminder_set)
        self.goal_list.append(row)

    def _on_goal_changed(self, row: GoalRow) -> None:
        """Handle goal modification."""
        self._save_goals()
        self._apply_filters()

    def _update_dependency_badges(self) -> None:
        """Update blocked-by-parent badges across all GoalRows."""
        rows = []
        child = self.goal_list.get_first_child()
        while child is not None:
            if isinstance(child, GoalRow):
                rows.append(child)
            child = child.get_next_sibling()
        by_id = {r.id: r for r in rows}
        for r in rows:
            parent = by_id.get(r.parent_id) if r.parent_id else None
            blocked = bool(parent and not parent.completed)
            r.set_blocked_by_parent(blocked, parent.goal_title if parent else "")

    def _on_duplicate_goal(self, row: GoalRow) -> None:
        """Duplicate a goal and its subtasks with fresh IDs."""
        snap = self._snapshot_goal_row(row)
        id_map = {}
        new_tasks = []
        for t in snap.get("tasks", []):
            old_id = t.get("id", "")
            new_id = uuid.uuid4().hex
            if old_id:
                id_map[old_id] = new_id
            new_t = dict(t)
            new_t["id"] = new_id
            new_t["completed"] = False
            new_t["completion_date"] = ""
            new_tasks.append(new_t)
        for new_t in new_tasks:
            p_id = new_t.get("parent_id", "")
            new_t["parent_id"] = id_map.get(p_id, "") if p_id else ""

        new_title = f"{snap['title']} (Copy)"
        self._add_goal(
            new_title,
            snap.get("description", ""),
            False,
            new_tasks,
            None,
            end_date=snap.get("end_date", ""),
            id=uuid.uuid4().hex,
            parent_id=snap.get("parent_id", ""),
            depth=row.depth,
            color=snap.get("color"),
            end_time=snap.get("end_time", ""),
            recurrence=snap.get("recurrence", "none"),
            recurrence_days=snap.get("recurrence_days", ""),
            goal_type=snap.get("goal_type", "checklist"),
            current_value=0.0,
            target_value=snap.get("target_value", 10.0),
            unit=snap.get("unit", ""),
            target_year=snap.get("target_year"),
            priority=snap.get("priority", "medium"),
            category=snap.get("category", ""),
            notes=[],
        )
        self._reorder_goals()
        self._save_goals()
        self._apply_filters()
        self._update_empty_state()
        self._update_summary()
        if hasattr(self, "toast_overlay"):
            self.toast_overlay.add_toast(Adw.Toast.new(f"Duplicated '{snap['title']}'"))

    def _on_move_goal_next_year(self, row: GoalRow) -> None:
        """Move pending tasks of a goal to next year, keeping closed tasks in current year."""
        if row.completed or row.moved_to_year:
            return
        source_year = row.target_year
        next_year = source_year + 1
        snap = self._snapshot_goal_row(row)
        kept_goal, next_goal = split_goal_for_next_year(snap, next_year, source_year=source_year)

        row.mark_moved_to_next_year(next_year, kept_goal["tasks"])
        self._add_goal(
            next_goal["title"],
            next_goal.get("description", ""),
            False,
            next_goal.get("tasks", []),
            next_goal.get("created_at"),
            end_date=next_goal.get("end_date", ""),
            id=next_goal["id"],
            parent_id=next_goal.get("parent_id", ""),
            depth=row.depth,
            color=next_goal.get("color"),
            end_time=next_goal.get("end_time", ""),
            recurrence=next_goal.get("recurrence", "none"),
            recurrence_days=next_goal.get("recurrence_days", ""),
            goal_type=next_goal.get("goal_type", "checklist"),
            current_value=next_goal.get("current_value", 0.0),
            target_value=next_goal.get("target_value", 10.0),
            unit=next_goal.get("unit", ""),
            target_year=next_year,
            rolled_over_from=next_goal.get("rolled_over_from"),
            priority=next_goal.get("priority", "medium"),
            category=next_goal.get("category", ""),
            notes=next_goal.get("notes", []),
        )

        self._reorder_goals()
        self._save_goals()
        self._rebuild_year_sidebar(self._get_goals_data())
        self._apply_filters()
        self._update_empty_state()
        self._update_summary()
        if hasattr(self, "toast_overlay"):
            self.toast_overlay.add_toast(
                Adw.Toast.new(f"Moved '{row.goal_title}' and pending tasks to {next_year}")
            )

    def _snapshot_goal_row(self, row: GoalRow) -> dict:
        return {
            "id": row.id,
            "parent_id": row.parent_id,
            "title": row.goal_title,
            "description": row.description,
            "completed": row.completed,
            "tasks": row.get_tasks(),
            "created_at": row.created_at,
            "end_date": row.end_date,
            "end_time": row.end_time,
            "completion_date": getattr(row, "_completion_date", ""),
            "color": row.color,
            "recurrence": row.recurrence,
            "recurrence_days": row.recurrence_days,
            "goal_type": row.goal_type,
            "current_value": row.current_value,
            "target_value": row.target_value,
            "unit": row.unit,
            "target_year": row.target_year,
            "rolled_over_from": row.rolled_over_from,
            "moved_to_year": row.moved_to_year,
            "priority": row.priority,
            "category": row.category,
            "notes": row.notes,
        }

    def _on_goal_deleted(self, row: GoalRow) -> None:
        """Handle goal deletion with Undo toast."""
        snapshot = self._snapshot_goal_row(row)
        self._undo_stack.append(("goal", snapshot))
        self.goal_list.remove(row)
        self._save_goals()
        self._update_empty_state()
        self._apply_filters()
        self._show_undo_toast(f"Deleted goal '{snapshot['title']}'")

    def _on_subtask_deleted(self, row: GoalRow, task_snapshot: dict) -> None:
        """Record deleted subtask for Undo toast."""
        self._undo_stack.append(("task", (row.id, task_snapshot)))
        self._show_undo_toast(f"Deleted task '{task_snapshot.get('text', '')}'")

    def _show_undo_toast(self, title: str) -> None:
        if not hasattr(self, "toast_overlay"):
            return
        toast = Adw.Toast.new(title)
        toast.set_timeout(5)
        toast.set_button_label("Undo")
        toast.connect("button-clicked", lambda _t: self._undo_last_delete())
        self.toast_overlay.add_toast(toast)

    def _undo_last_delete(self) -> None:
        """Restore the most recently deleted goal or subtask."""
        if not self._undo_stack:
            return
        kind, payload = self._undo_stack.pop()
        if kind == "goal":
            self._add_goal(
                payload["title"],
                payload["description"],
                payload["completed"],
                payload["tasks"],
                payload["created_at"],
                payload["end_date"],
                payload["id"],
                payload["parent_id"],
                0,
                payload["color"],
                payload["end_time"],
                payload["recurrence"],
                payload["recurrence_days"],
                payload["goal_type"],
                payload["current_value"],
                payload["target_value"],
                payload["unit"],
                payload["target_year"],
                payload["rolled_over_from"],
                payload["priority"],
                payload["category"],
                payload["notes"],
                moved_to_year=payload.get("moved_to_year"),
            )
            if payload.get("completion_date"):
                last = self.goal_list.get_last_child()
                if isinstance(last, GoalRow):
                    last._completion_date = payload["completion_date"]
                    last._update_days_remaining()
            self._reorder_goals()
            self._save_goals()
            self._update_empty_state()
            self._apply_filters()
        elif kind == "task":
            goal_id, task_dict = payload
            row = self.goal_list.get_first_child()
            while row is not None:
                if isinstance(row, GoalRow) and row.id == goal_id:
                    row.restore_subtask(task_dict)
                    break
                row = row.get_next_sibling()
            self._apply_filters()

    def _on_reminder_set(self, row: GoalRow, task_text: str, date_str: str) -> None:
        """Handle reminder-set signal from a goal row."""
        title = "Reminder Set"
        body = f"Reminder set for '{task_text}' on {date_str}"
        self.notification_manager.send_notification(title, body, "reminder-set-feedback")

    def _on_edit_requested(self, row: GoalRow) -> None:
        """Handle edit request for a goal."""
        # Get possible parents (avoiding self and descendants)
        possible_parents = []
        all_goals = self._get_goals_data()
        
        # Get descendants
        descendants = set()
        to_check = [row.id]
        while to_check:
            curr_id = to_check.pop()
            for g in all_goals:
                if g.get("parent_id") == curr_id:
                    if g["id"] not in descendants:
                        descendants.add(g["id"])
                        to_check.append(g["id"])
        
        for g in all_goals:
            if g["id"] != row.id and g["id"] not in descendants:
                possible_parents.append((g["id"], g["title"]))

        dialog = EditGoalDialog(row.goal_title, row.description, row.end_date, row.parent_id, row.color, possible_parents, row.end_time, getattr(row, "_completion_date", ""), row.goal_type, row.current_value, row.target_value, row.unit, row.target_year, row.priority, row.category, row.notes)
        dialog.connect("save", self._on_edit_save, row)
        dialog.present(self)

    def _on_edit_save(self, dialog: EditGoalDialog, title: str, description: str, end_date: str, parent_id: str, color: str, end_time: str, completion_date: str, goal_type: str, current_value: float, target_value: float, unit: str, target_year: int, row: GoalRow) -> None:
        """Handle save from edit dialog."""
        row.update_details(title, description, end_date, parent_id, color, end_time, completion_date, goal_type, current_value, target_value, unit, target_year, dialog.priority, dialog.category, dialog.notes)
        self._reorder_goals()
        self._apply_filters()
        self._save_goals()

    def _load_goals(self) -> None:
        """Load goals from storage."""
        # Clear existing list
        row = self.goal_list.get_first_child()
        while row is not None:
            next_row = row.get_next_sibling()
            self.goal_list.remove(row)
            row = next_row
            
        goals = load_tasks()
        curr_year = date.today().year
        goals, rolled_count = rollover_incomplete_goals(goals, target_year=curr_year)
        if rolled_count > 0:
            save_tasks(goals)

        for goal in goals:
            g_end_date = goal.get("end_date", "")
            g_tasks = goal.get("tasks", [])
            g_year = goal.get("target_year") or curr_year
            self._add_goal(
                goal.get("title", goal.get("text", "")),  # Backward compat
                goal.get("description", ""),
                goal.get("completed", False),
                g_tasks,
                goal.get("created_at"),
                g_end_date,
                goal.get("id"),
                goal.get("parent_id", ""),
                goal.get("depth", 0),
                goal.get("color", None),
                goal.get("end_time", ""),
                goal.get("recurrence") or "none",
                goal.get("recurrence_days") or "",
                goal.get("goal_type") or "checklist",
                goal.get("current_value", 0.0),
                goal.get("target_value", 10.0),
                goal.get("unit", ""),
                g_year,
                goal.get("rolled_over_from"),
                goal.get("priority", "medium"),
                goal.get("category", ""),
                goal.get("notes", []),
                moved_to_year=goal.get("moved_to_year"),
            )
            if goal.get("completion_date"):
                row = self.goal_list.get_last_child()
                if isinstance(row, GoalRow):
                    row._completion_date = goal["completion_date"]
                    row._update_days_remaining()
        
        self._last_loaded_mtime = self._get_tasks_mtime()
        self._reorder_goals()
        if self._selected_year is None:
            self.goals_group.set_title("Goals · All Years")
        else:
            self.goals_group.set_title(f"Goals · {self._selected_year}")
        self._apply_filters()

        if rolled_count > 0 and hasattr(self, "toast_overlay"):
            noun = "goal" if rolled_count == 1 else "goals"
            self.toast_overlay.add_toast(
                Adw.Toast.new(f"Automatically carried over {rolled_count} incomplete {noun} to {curr_year}")
            )

    def _save_goals(self) -> None:
        """Save all goals to storage."""
        goals = []
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow):
                goals.append({
                    "id": row.id,
                    "parent_id": row.parent_id,
                    "title": row.goal_title,
                    "description": row.description,
                    "completed": row.completed,
                    "tasks": row.get_tasks(),
                    "created_at": row.created_at,
                    "end_date": row.end_date,
                    "end_time": row.end_time,
                    "completion_date": getattr(row, "_completion_date", ""),
                    "color": row.color,
                    "recurrence": row.recurrence,
                    "recurrence_days": row.recurrence_days,
                    "goal_type": row.goal_type,
                    "current_value": row.current_value,
                    "target_value": row.target_value,
                    "unit": row.unit,
                    "target_year": row.target_year,
                    "rolled_over_from": row.rolled_over_from,
                    "moved_to_year": row.moved_to_year,
                    "priority": row.priority,
                    "category": row.category,
                    "notes": row.notes
                })
            row = row.get_next_sibling()
        save_tasks(goals)
        self._last_loaded_mtime = self._get_tasks_mtime()
        self._update_summary_from_list(goals)
    
    def _reorder_goals(self) -> None:
        """Reorder goals to show hierarchy and update indentation."""
        # 1. Collect all rows
        all_rows = []
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow):
                all_rows.append(row)
            row = row.get_next_sibling()
        
        if not all_rows:
            return

        # 2. Identify hierarchy
        # Sort all_rows before building hierarchy to ensure consistent ordering within groups
        prio_rank = {"high": 0, "medium": 1, "low": 2}
        all_rows.sort(key=lambda r: (
            r.completed,
            r.end_date == "",
            r.end_date,
            prio_rank.get(r.priority, 1),
            r.end_time
        ))

        goals_by_parent = {}
        top_level = []
        rows_by_id = {r.id: r for r in all_rows}
        
        for r in all_rows:
            p_id = r.parent_id
            if not p_id or p_id not in rows_by_id:
                top_level.append(r)
            else:
                if p_id not in goals_by_parent:
                    goals_by_parent[p_id] = []
                goals_by_parent[p_id].append(r)
        
        # 3. Flatten hierarchy in DFS order
        ordered_rows = []
        def dfs(rows, depth):
            for r in rows:
                r.depth = depth
                ordered_rows.append(r)
                if r.id in goals_by_parent:
                    dfs(goals_by_parent[r.id], depth + 1)
        
        dfs(top_level, 0)
        
        # 4. Re-populate the Gtk.ListBox
        # Note: We can use Gtk.ListBox.reorder_child in Gtk 3, 
        # but in Gtk 4 we need to remove and re-append or use a sort function.
        # Actually, Gtk4 ListBox has insert() which can be used to reorder.
        # But removing and re-adding is easiest to ensure exact DFS order.
        
        for r in all_rows:
            self.goal_list.remove(r)
            
        for r in ordered_rows:
            self.goal_list.append(r)
    
    def _update_summary(self) -> None:
        """Update summary from current widget state."""
        goals = []
        row = self.goal_list.get_first_child()
        while row is not None:
            if isinstance(row, GoalRow):
                goals.append({
                    "id": row.id,
                    "title": row.goal_title,
                    "completed": row.completed,
                    "end_date": row.end_date,
                    "completion_date": getattr(row, "_completion_date", ""),
                    "tasks": row.get_tasks(),
                    "color": row.color,
                    "target_year": row.target_year,
                    "priority": row.priority,
                    "category": row.category,
                    "notes": row.notes
                })
            row = row.get_next_sibling()
        self._update_summary_from_list(goals)

    def _update_summary_from_list(self, goals: list) -> None:
        """Update the summary widget with the given list of goals."""
        self._rebuild_year_sidebar(goals)
        self._rebuild_category_filter(goals)
        sel_year = getattr(self, "_selected_year", None)
        view_goals = [g for g in goals if sel_year is None or (g.get("target_year") or date.today().year) == sel_year]

        total_goals = len(view_goals)
        completed_goals = sum(1 for g in view_goals if g.get("completed", False))
        
        total_tasks = 0
        completed_tasks = 0
        
        for goal in view_goals:
            tasks = goal.get("tasks", [])
            total_tasks += len(tasks)
            completed_tasks += sum(1 for t in tasks if t.get("completed", False))

        self.pie_charts_widget.update_data(completed_goals, total_goals, completed_tasks, total_tasks, view_goals)
        self.summary_widget.update_data(view_goals)
        self.timeline_widget.update_data(view_goals)
        self.timer_widget.update_data(view_goals)
        self.notification_widget.update_data(view_goals)
        self.calendar_widget.update_data(view_goals)

    def _update_empty_state(self) -> None:
        """Show or hide the empty state message."""
        has_goals = self.goal_list.get_first_child() is not None
        self.empty_label.set_visible(not has_goals)
        self.goals_group.set_visible(has_goals)
