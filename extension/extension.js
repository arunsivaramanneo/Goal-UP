import GLib from 'gi://GLib';
import St from 'gi://St';
import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import { Extension, gettext as _ } from 'resource:///org/gnome/shell/extensions/extension.js';

const DATA_DIR = GLib.build_filenamev([GLib.get_user_data_dir(), 'goal-up']);
const TASKS_PATH = GLib.build_filenamev([DATA_DIR, 'tasks.json']);

export default class GoalUPExtension extends Extension {
    enable() {
        this._tasks = [];
        this._nextDeadline = null;
        this._overdueCount = 0;

        this._indicator = new PanelMenu.Button(0.0, 'Goal-UP Indicator', false);

        const box = new St.BoxLayout({
            vertical: false,
            style_class: 'panel-status-menu-box',
        });

        this._icon = new St.Icon({
            icon_name: 'appointment-soon-symbolic',
            style_class: 'system-status-icon',
        });
        box.add_child(this._icon);

        this._label = new St.Label({
            text: _('Loading...'),
            y_align: Clutter.ActorAlign.CENTER,
            style_class: 'goal-up-panel-label',
        });
        box.add_child(this._label);

        this._indicator.add_child(box);

        Main.panel.addToStatusArea(this.uuid, this._indicator);

        this._setupFileMonitor();
        this._refreshData();
        this._updateLoop();
    }

    disable() {
        if (this._fileMonitor) {
            if (this._monitorChangedId) {
                this._fileMonitor.disconnect(this._monitorChangedId);
                this._monitorChangedId = null;
            }
            this._fileMonitor.cancel();
            this._fileMonitor = null;
        }
        if (this._timeout) {
            GLib.Source.remove(this._timeout);
            this._timeout = null;
        }
        if (this._dataTimeout) {
            GLib.Source.remove(this._dataTimeout);
            this._dataTimeout = null;
        }
        if (this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }
        this._tasks = null;
        this._nextDeadline = null;
    }

    _setupFileMonitor() {
        try {
            const file = Gio.File.new_for_path(TASKS_PATH);
            this._fileMonitor = file.monitor_file(Gio.FileMonitorFlags.NONE, null);
            this._monitorChangedId = this._fileMonitor.connect('changed', (_m, _f, _other, eventType) => {
                if (
                    eventType === Gio.FileMonitorEvent.CHANGES_DONE_HINT ||
                    eventType === Gio.FileMonitorEvent.CREATED ||
                    eventType === Gio.FileMonitorEvent.DELETED
                ) {
                    this._refreshData();
                }
            });
        } catch (e) {
            console.error(`Goal-UP: Could not monitor tasks file: ${e}`);
        }
    }

    _updateLoop() {
        this._updateDisplay();
        this._timeout = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            this._updateDisplay();
            return GLib.SOURCE_CONTINUE;
        });

        // Fallback periodic refresh every 60s
        this._dataTimeout = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 60, () => {
            this._refreshData();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _refreshData() {
        try {
            const file = Gio.File.new_for_path(TASKS_PATH);
            if (!file.query_exists(null)) {
                this._tasks = [];
                this._computeStats();
                this._rebuildMenu();
                this._updateDisplay();
                return;
            }
            const [success, contents] = file.load_contents(null);
            if (success) {
                this._tasks = JSON.parse(new TextDecoder().decode(contents));
                this._computeStats();
                this._rebuildMenu();
                this._updateDisplay();
            }
        } catch (e) {
            console.error(`Goal-UP: Error loading data: ${e}`);
        }
    }

    _computeStats() {
        if (!this._tasks) return;
        const now = new Date();
        const upcoming = [];
        let overdueCount = 0;

        this._tasks.forEach(g => {
            if (!g.completed && g.end_date) {
                const dtStr = g.end_date + ' ' + (g.end_time || '23:59:59');
                const dt = new Date(dtStr.replace(/-/g, '/'));
                if (!Number.isNaN(dt.getTime())) {
                    if (dt > now) {
                        upcoming.push({ dt, title: g.title || 'Goal', type: 'Goal' });
                    } else {
                        overdueCount += 1;
                    }
                }
            }

            (g.tasks || []).forEach(t => {
                if (!t.completed && t.end_date) {
                    const dtStr = t.end_date + ' ' + (t.end_time || '23:59:59');
                    const dt = new Date(dtStr.replace(/-/g, '/'));
                    if (!Number.isNaN(dt.getTime())) {
                        if (dt > now) {
                            upcoming.push({ dt, title: t.text || 'Task', type: 'Task' });
                        } else {
                            overdueCount += 1;
                        }
                    }
                }
            });
        });

        this._overdueCount = overdueCount;
        if (upcoming.length > 0) {
            upcoming.sort((a, b) => a.dt - b.dt);
            this._nextDeadline = upcoming[0];
        } else {
            this._nextDeadline = null;
        }
    }

    _rebuildMenu() {
        if (!this._indicator) return;
        this._indicator.menu.removeAll();

        const goals = this._tasks || [];
        const totalGoals = goals.length;
        const completedGoals = goals.filter(g => g.completed).length;

        let totalTasks = 0;
        let completedTasks = 0;
        goals.forEach(g => {
            const tasks = g.tasks || [];
            totalTasks += tasks.length;
            completedTasks += tasks.filter(t => t.completed).length;
        });

        // Header summary
        const headerItem = new PopupMenu.PopupMenuItem(_('Goal-UP Overview'), { reactive: false });
        headerItem.label.add_style_class_name('goal-up-menu-header');
        this._indicator.menu.addMenuItem(headerItem);

        const statsItem = new PopupMenu.PopupMenuItem(
            `Goals: ${completedGoals}/${totalGoals}  ·  Tasks: ${completedTasks}/${totalTasks}`,
            { reactive: false }
        );
        statsItem.label.add_style_class_name('goal-up-menu-stat');
        this._indicator.menu.addMenuItem(statsItem);

        if (this._overdueCount > 0) {
            const overdueItem = new PopupMenu.PopupMenuItem(
                `⚠ ${this._overdueCount} overdue item${this._overdueCount === 1 ? '' : 's'}`,
                { reactive: false }
            );
            overdueItem.label.add_style_class_name('goal-up-menu-overdue');
            this._indicator.menu.addMenuItem(overdueItem);
        }

        // Numeric goals progress preview (if any active numeric goals exist)
        const numericGoals = goals.filter(g => !g.completed && g.goal_type === 'numeric');
        if (numericGoals.length > 0) {
            this._indicator.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            numericGoals.slice(0, 4).forEach(g => {
                const cur = Number(g.current_value || 0);
                const tgt = Math.max(1, Number(g.target_value || 10));
                const pct = Math.min(100, Math.round((cur / tgt) * 100));
                const unit = g.unit ? ` ${g.unit}` : '';
                const item = new PopupMenu.PopupMenuItem(
                    `${g.title}: ${cur}/${tgt}${unit} (${pct}%)`,
                    { reactive: false }
                );
                item.label.add_style_class_name('goal-up-menu-stat');
                this._indicator.menu.addMenuItem(item);
            });
        }

        this._indicator.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        const openItem = new PopupMenu.PopupMenuItem(_('Open Goal-UP'));
        openItem.connect('activate', () => this._openGoalUpApp());
        this._indicator.menu.addMenuItem(openItem);

        const refreshItem = new PopupMenu.PopupMenuItem(_('Refresh'));
        refreshItem.connect('activate', () => this._refreshData());
        this._indicator.menu.addMenuItem(refreshItem);
    }

    _updateDisplay() {
        if (!this._label) return;

        if (this._overdueCount > 0) {
            this._label.add_style_class_name('goal-up-panel-overdue');
        } else {
            this._label.remove_style_class_name('goal-up-panel-overdue');
        }

        if (!this._nextDeadline) {
            if (this._overdueCount > 0) {
                this._label.set_text(`${this._overdueCount} Overdue`);
            } else {
                this._label.set_text(_('No Deadlines'));
            }
            return;
        }

        const now = new Date();
        const diff = this._nextDeadline.dt - now;

        if (diff <= 0) {
            this._refreshData();
            return;
        }

        let seconds = Math.floor(diff / 1000);
        const days = Math.floor(seconds / 86400);
        seconds %= 86400;
        const hours = Math.floor(seconds / 3600);
        seconds %= 3600;
        const minutes = Math.floor(seconds / 60);
        seconds %= 60;

        let timeStr = '';
        if (days > 0) timeStr += `${days}d `;
        timeStr += `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;

        const overduePrefix = this._overdueCount > 0 ? `(${this._overdueCount}!) ` : '';
        this._label.set_text(`${overduePrefix}${this._nextDeadline.title}: ${timeStr}`);
    }

    _openGoalUpApp() {
        let app;

        try {
            app = Gio.DesktopAppInfo.new('goal-up.desktop');
            if (app) {
                app.launch([], null);
                return;
            }
        } catch (e) {
            console.error(`Goal-UP: desktop entry launch failed: ${e}`);
        }

        try {
            app = Gio.AppInfo.create_from_commandline('goal-up', 'Goal-UP', Gio.AppInfoCreateFlags.NONE);
            if (app) {
                app.launch([], null);
            }
        } catch (e) {
            console.error(`Goal-UP: fallback command launch failed: ${e}`);
        }
    }
}
