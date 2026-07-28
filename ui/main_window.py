from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Iterable

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QStackedWidget, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QTreeWidget, QTreeWidgetItem, QCheckBox,
    QComboBox, QSpinBox, QFileDialog, QMessageBox, QGroupBox,
    QButtonGroup, QStatusBar, QProgressBar,
)

from core import __version__
from core import cleaner, disk_analyzer, duplicate_finder, health_check
from core import registry_cleaner, software_updater, startup_manager
from core import uninstaller, browser_cleaner, driver_updater
from ui.styles import STYLESHEET


# ---------- Worker -----------------------------------------------------------

class Worker(QThread):
    """Run any callable in a background thread and emit its result."""
    progress = pyqtSignal(str)
    finished_with = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn: Callable, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self):
        try:
            if "progress_cb" in self._fn.__code__.co_varnames:
                self._kwargs["progress_cb"] = lambda *a: self.progress.emit(
                    " · ".join(str(x) for x in a)
                )
            result = self._fn(*self._args, **self._kwargs)
            self.finished_with.emit(result)
        except Exception as e:
            self.failed.emit(str(e))


# ---------- Small UI helpers -------------------------------------------------

def card(title: str, value: str, sub: str = "") -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    f.setMinimumHeight(110)
    lay = QVBoxLayout(f)
    lay.setContentsMargins(18, 14, 18, 14)
    lbl = QLabel(title); lbl.setObjectName("stat_label")
    val = QLabel(value); val.setObjectName("stat_value")
    lay.addWidget(lbl); lay.addWidget(val)
    if sub:
        s = QLabel(sub); s.setObjectName("stat_label"); lay.addWidget(s)
    lay.addStretch()
    f.value_label = val          # type: ignore[attr-defined]
    f.sub_label = s if sub else None  # type: ignore[attr-defined]
    return f


def header(title: str, subtitle: str = "") -> QVBoxLayout:
    lay = QVBoxLayout()
    t = QLabel(title); t.setObjectName("title")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle); s.setObjectName("subtitle")
        lay.addWidget(s)
    return lay


def push(text: str, kind: str = "primary") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(f"{kind}_btn")
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def table(headers: Iterable[str], sortable: bool = True) -> QTableWidget:
    t = QTableWidget(0, len(list(headers)))
    t.setHorizontalHeaderLabels(list(headers))
    t.horizontalHeader().setStretchLastSection(True)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setAlternatingRowColors(False)
    t.setSortingEnabled(sortable)
    return t


# ---------- Checkable-row helpers --------------------------------------------
#
# Rows that need a per-row checkbox use a checkable QTableWidgetItem (rather
# than a QCheckBox set via setCellWidget) so the checkbox travels with its
# row when the table is sorted — cell widgets do not move when QTableWidget
# re-sorts, which would otherwise silently desync the checkbox from its data.

def checkable_item(checked: bool, payload=None) -> QTableWidgetItem:
    it = QTableWidgetItem()
    it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
    it.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
    if payload is not None:
        it.setData(Qt.ItemDataRole.UserRole, payload)
    return it


def checked_payloads(t: QTableWidget, col: int = 0) -> list:
    out = []
    for r in range(t.rowCount()):
        it = t.item(r, col)
        if it and it.checkState() == Qt.CheckState.Checked:
            out.append(it.data(Qt.ItemDataRole.UserRole))
    return out


def set_all_checked(t: QTableWidget, checked: bool, col: int = 0):
    state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
    for r in range(t.rowCount()):
        it = t.item(r, col)
        if it:
            it.setCheckState(state)


@dataclass
class NavEntry:
    key: str
    label: str
    icon: str  # unicode glyph; works without an icon file


NAV = [
    NavEntry("dashboard", "Dashboard",       "▦"),
    NavEntry("cleaner",   "System Cleaner",  "✦"),
    NavEntry("browsers",  "Browsers",        "◯"),
    NavEntry("registry",  "Registry",        "⌘"),
    NavEntry("disk",      "Disk Analyzer",   "◷"),
    NavEntry("dupes",     "Duplicates",      "⎘"),
    NavEntry("startup",   "Startup",         "⏵"),
    NavEntry("uninstall", "Uninstaller",     "✕"),
    NavEntry("updates",   "Updates",         "↑"),
    NavEntry("drivers",   "Drivers",         "⚙"),
    NavEntry("health",    "Health Check",    "♡"),
    NavEntry("processes", "Processes",       "▤"),
]


# ---------- Page base ---------------------------------------------------------
#
# One controller per nav entry. Each page owns its own widgets and scan state;
# MainWindow only owns shared infra (sidebar, stack, status bar, worker
# plumbing) and wiring. This replaces a single ~950-line MainWindow that
# graphify flagged as a god object bridging every community in the codebase —
# every page's build/scan/populate/clean methods lived on one class, so it
# structurally touched everything.

class Page:
    key: str = ""

    def __init__(self, win: "MainWindow"):
        self.win = win

    def build(self) -> QWidget:
        raise NotImplementedError

    def run(self, fn, on_done, *args, label="Working…", **kwargs):
        self.win._run(fn, on_done, *args, label=label, **kwargs)

    def switch_to(self, key: str):
        self.win._switch_to(key)

    @property
    def status(self):
        return self.win.status


# ============ DASHBOARD ======================================================

class DashboardPage(Page):
    key = "dashboard"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(18)
        v.addLayout(header("Dashboard", "An overview of your system's current status"))

        grid = QGridLayout(); grid.setSpacing(14)
        self.dash_disk    = card("Primary disk", "—")
        self.dash_ram     = card("Memory used",  "—")
        self.dash_cpu     = card("CPU usage",    "—")
        self.dash_temp    = card("Temp files",   "—")
        self.dash_recycle = card("Recycle bin",  "—")
        self.dash_startup = card("Startup items","—")
        for i, c in enumerate([self.dash_disk, self.dash_ram, self.dash_cpu,
                                self.dash_temp, self.dash_recycle, self.dash_startup]):
            grid.addWidget(c, i // 3, i % 3)
        v.addLayout(grid)

        actions = QGroupBox("Quick actions")
        a = QHBoxLayout(actions); a.setSpacing(10)
        b1 = push("Clean temp files");   b1.clicked.connect(lambda: self.switch_to("cleaner"))
        b2 = push("Empty recycle bin", "secondary"); b2.clicked.connect(self._empty_recycle)
        b3 = push("Flush DNS",          "secondary"); b3.clicked.connect(self._flush_dns)
        b4 = push("Run health check",   "secondary"); b4.clicked.connect(lambda: self.switch_to("health"))
        for b in (b1, b2, b3, b4):
            a.addWidget(b)
        a.addStretch()
        v.addWidget(actions)

        refresh = push("Refresh", "secondary")
        refresh.clicked.connect(self._refresh)
        v.addWidget(refresh, 0, Qt.AlignmentFlag.AlignLeft)
        v.addStretch()

        self._refresh()
        return p

    def _refresh(self):
        try:
            drives = disk_analyzer.get_drives()
            if drives:
                info = disk_analyzer.get_drive_info(drives[0])
                pct = info["used"] / info["total"] * 100 if info["total"] else 0
                self.dash_disk.value_label.setText(f"{pct:.0f}%")
            else:
                self.dash_disk.value_label.setText("N/A")
        except Exception:
            self.dash_disk.value_label.setText("?")

        import psutil
        self.dash_ram.value_label.setText(f"{psutil.virtual_memory().percent:.0f}%")
        self.dash_cpu.value_label.setText(f"{psutil.cpu_percent(0.1):.0f}%")
        self.dash_recycle.value_label.setText(cleaner.format_size(cleaner.get_recycle_bin_size()))
        try:
            self.dash_startup.value_label.setText(str(len(startup_manager.get_startup_items())))
        except Exception:
            self.dash_startup.value_label.setText("?")
        self.dash_temp.value_label.setText("scanning…")
        self.run(cleaner.scan_temp_files,
                 lambda items: self.dash_temp.value_label.setText(
                     cleaner.format_size(sum(i["size"] for i in items))),
                 label="Scanning temp")

    def _empty_recycle(self):
        if QMessageBox.question(self.win, "Empty recycle bin",
                                "Permanently delete everything in the recycle bin?") \
                != QMessageBox.StandardButton.Yes:
            return
        ok = cleaner.empty_recycle_bin()
        self.status.showMessage("Recycle bin emptied" if ok else "Could not empty recycle bin")
        self._refresh()

    def _flush_dns(self):
        ok = cleaner.flush_dns()
        QMessageBox.information(self.win, "Flush DNS",
                                "DNS cache flushed." if ok else "Flush failed.")


# ============ SYSTEM CLEANER ==================================================

class CleanerPage(Page):
    key = "cleaner"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("System Cleaner", "Reclaim space from temporary & cache files"))

        self.table = table(["", "Item", "Path", "Size"])
        self.table.setColumnWidth(0, 30)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 480)
        self.table.itemChanged.connect(
            lambda it: self._update_total() if it.column() == 0 else None)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.total_label = QLabel("Total selected: 0 B")
        self.total_label.setObjectName("subtitle")
        row.addWidget(self.total_label); row.addStretch()
        sel_all = push("Select all", "secondary")
        sel_all.clicked.connect(lambda: (set_all_checked(self.table, True), self._update_total()))
        sel_none = push("Select none", "secondary")
        sel_none.clicked.connect(lambda: (set_all_checked(self.table, False), self._update_total()))
        scan = push("Scan", "secondary"); scan.clicked.connect(self._scan)
        clean = push("Clean selected"); clean.clicked.connect(self._clean)
        row.addWidget(sel_all); row.addWidget(sel_none); row.addWidget(scan); row.addWidget(clean)
        v.addLayout(row)
        return p

    def _scan(self):
        self.table.setRowCount(0)
        self.run(cleaner.scan_temp_files, self._populate, label="Scanning")

    def _populate(self, items: list):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(items))
        for r, item in enumerate(items):
            self.table.setItem(r, 0, checkable_item(item["selected"], payload=item))
            self.table.setItem(r, 1, QTableWidgetItem(item["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(item["path"]))
            self.table.setItem(r, 3, QTableWidgetItem(cleaner.format_size(item["size"])))
        self.table.setSortingEnabled(True)
        self._update_total()

    def _update_total(self):
        total = sum(it["size"] for it in checked_payloads(self.table))
        self.total_label.setText(f"Total selected: {cleaner.format_size(total)}")

    def _clean(self):
        selected = checked_payloads(self.table)
        if not selected:
            return
        if QMessageBox.question(self.win, "Confirm",
                                f"Delete {len(selected)} item(s)?") != QMessageBox.StandardButton.Yes:
            return

        def done(result):
            cleaned, errors = result
            QMessageBox.information(self.win, "Done",
                f"Freed {cleaner.format_size(cleaned)}\nErrors: {errors}")
            self._scan()
        self.run(cleaner.clean_items, done, selected, label="Cleaning")


# ============ BROWSERS ========================================================

class BrowserPage(Page):
    key = "browsers"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Browsers", "Clear cache, cookies and history"))

        opts = QGroupBox("Browsers")
        opts_lay = QHBoxLayout(opts)
        self.browser_checks: dict[str, QCheckBox] = {}
        for name in browser_cleaner.get_installed_browsers():
            cb = QCheckBox(name); cb.setChecked(True)
            self.browser_checks[name] = cb
            opts_lay.addWidget(cb)
        opts_lay.addStretch()
        v.addWidget(opts)

        types = QGroupBox("Data to clean")
        tl = QHBoxLayout(types)
        self.data_checks = {
            "cache": QCheckBox("Cache"),
            "cookies": QCheckBox("Cookies"),
            "history": QCheckBox("History"),
        }
        self.data_checks["cache"].setChecked(True)
        for cb in self.data_checks.values():
            tl.addWidget(cb)
        tl.addStretch()
        v.addWidget(types)

        self.table = table(["", "Browser", "Type", "Path", "Size"])
        self.table.setColumnWidth(0, 30)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.total_label = QLabel("0 B")
        self.total_label.setObjectName("subtitle")
        row.addWidget(self.total_label); row.addStretch()
        sel_all = push("Select all", "secondary")
        sel_all.clicked.connect(lambda: set_all_checked(self.table, True))
        sel_none = push("Select none", "secondary")
        sel_none.clicked.connect(lambda: set_all_checked(self.table, False))
        scan = push("Scan", "secondary"); scan.clicked.connect(self._scan)
        clean = push("Clean selected"); clean.clicked.connect(self._clean)
        row.addWidget(sel_all); row.addWidget(sel_none); row.addWidget(scan); row.addWidget(clean)
        v.addLayout(row)
        return p

    def _scan(self):
        browsers = [n for n, cb in self.browser_checks.items() if cb.isChecked()]
        types = [k for k, cb in self.data_checks.items() if cb.isChecked()]
        if not browsers or not types:
            QMessageBox.information(self.win, "Select", "Pick at least one browser and data type.")
            return
        self.table.setRowCount(0)
        self.run(browser_cleaner.scan_browser_data, self._populate,
                 browsers, types, label="Scanning")

    def _populate(self, items: list):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(items))
        total = 0
        for r, it in enumerate(items):
            self.table.setItem(r, 0, checkable_item(it["selected"], payload=it))
            self.table.setItem(r, 1, QTableWidgetItem(it["browser"]))
            self.table.setItem(r, 2, QTableWidgetItem(it["type"]))
            self.table.setItem(r, 3, QTableWidgetItem(it["path"]))
            self.table.setItem(r, 4, QTableWidgetItem(cleaner.format_size(it["size"])))
            total += it["size"]
        self.table.setSortingEnabled(True)
        self.total_label.setText(f"Total: {cleaner.format_size(total)}")

    def _clean(self):
        items = checked_payloads(self.table)
        if not items:
            return
        if QMessageBox.question(self.win, "Confirm",
                                f"Clean {len(items)} selected item(s)? "
                                "This will close affected browsers if files are locked.") \
                != QMessageBox.StandardButton.Yes:
            return
        def done(result):
            cleaned, errors = result
            QMessageBox.information(self.win, "Done",
                f"Freed {cleaner.format_size(cleaned)}\nErrors: {errors}")
            self._scan()
        self.run(browser_cleaner.clean_browser_items, done, items, label="Cleaning")


# ============ REGISTRY ========================================================

class RegistryPage(Page):
    key = "registry"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Registry Cleaner", "Find and fix orphaned registry entries"))

        warn = QLabel("Every fix is auto-backed up first — see Backups folder if you need to undo one.")
        warn.setObjectName("subtitle")
        v.addWidget(warn)

        self.table = table(["", "Category", "Key", "Value", "Data"])
        self.table.setColumnWidth(0, 30)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        backup = push("Backup HKCU…", "secondary"); backup.clicked.connect(self._backup)
        sel_all = push("Select all", "secondary")
        sel_all.clicked.connect(lambda: set_all_checked(self.table, True))
        sel_none = push("Select none", "secondary")
        sel_none.clicked.connect(lambda: set_all_checked(self.table, False))
        scan = push("Scan", "secondary"); scan.clicked.connect(self._scan)
        fix = push("Fix selected"); fix.clicked.connect(self._fix)
        row.addWidget(backup); row.addStretch()
        row.addWidget(sel_all); row.addWidget(sel_none); row.addWidget(scan); row.addWidget(fix)
        v.addLayout(row)
        return p

    def _backup(self):
        path, _ = QFileDialog.getSaveFileName(self.win, "Save backup", "hkcu_backup.reg",
                                              "Registry files (*.reg)")
        if not path:
            return
        ok = registry_cleaner.backup_registry(path)
        QMessageBox.information(self.win, "Backup", "Saved." if ok else "Backup failed.")

    def _scan(self):
        self.table.setRowCount(0)
        self.run(registry_cleaner.scan_registry, self._populate, label="Scanning registry")

    def _populate(self, issues: list):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(issues))
        for r, it in enumerate(issues):
            self.table.setItem(r, 0, checkable_item(it["selected"], payload=it))
            self.table.setItem(r, 1, QTableWidgetItem(it["category"]))
            self.table.setItem(r, 2, QTableWidgetItem(it["key"]))
            self.table.setItem(r, 3, QTableWidgetItem(it["value"]))
            self.table.setItem(r, 4, QTableWidgetItem(str(it["data"])))
        self.table.setSortingEnabled(True)

    def _fix(self):
        issues = checked_payloads(self.table)
        if not issues:
            return
        if QMessageBox.question(self.win, "Confirm",
                                f"Back up and apply fixes to {len(issues)} issue(s)?") \
                != QMessageBox.StandardButton.Yes:
            return

        def work(progress_cb=None):
            backup_dir = registry_cleaner.default_backup_dir()
            if progress_cb:
                progress_cb("Backing up affected keys")
            _, ok, fail = registry_cleaner.backup_issues(issues, backup_dir)
            fixed, errors = registry_cleaner.fix_registry_issues(issues, progress_cb=progress_cb)
            return fixed, errors, backup_dir, ok, fail

        def done(result):
            fixed, errors, backup_dir, backup_ok, backup_fail = result
            msg = f"Fixed {fixed}\nErrors: {errors}\n\nBackup: {backup_dir}\n({backup_ok} keys backed up"
            msg += f", {backup_fail} failed)" if backup_fail else ")"
            QMessageBox.information(self.win, "Done", msg)
            self._scan()
        self.run(work, done, label="Fixing")


# ============ DISK ANALYZER ===================================================

class DiskPage(Page):
    key = "disk"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Disk Analyzer", "Discover what's taking up space"))

        row = QHBoxLayout()
        self.combo = QComboBox()
        for d in disk_analyzer.get_drives():
            self.combo.addItem(d)
        row.addWidget(QLabel("Drive:")); row.addWidget(self.combo)
        row.addSpacing(20)
        row.addWidget(QLabel("Large file threshold:"))
        self.min_size = QSpinBox(); self.min_size.setRange(10, 100000); self.min_size.setValue(100)
        self.min_size.setSuffix(" MB")
        row.addWidget(self.min_size); row.addStretch()
        analyze = push("Analyze drive", "secondary"); analyze.clicked.connect(self._analyze)
        large = push("Find large files"); large.clicked.connect(self._large)
        row.addWidget(analyze); row.addWidget(large)
        v.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Size", "Path"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.tree, 1)
        return p

    def _analyze(self):
        drive = self.combo.currentText()
        if not drive:
            return
        self.tree.clear()
        self.run(disk_analyzer.analyze_folder, self._populate_tree, drive, label="Analyzing")

    def _populate_tree(self, results: list):
        def add(parent, items):
            for it in items[:50]:
                node = QTreeWidgetItem([it["name"],
                                        disk_analyzer.format_size(it["size"]),
                                        it["path"]])
                if parent is None:
                    self.tree.addTopLevelItem(node)
                else:
                    parent.addChild(node)
                if it.get("children"):
                    add(node, it["children"])
        add(None, results)

    def _large(self):
        drive = self.combo.currentText()
        if not drive:
            return
        self.tree.clear()
        self.run(disk_analyzer.find_large_files, self._populate_large,
                 drive, self.min_size.value(), label="Searching")

    def _populate_large(self, files: list):
        for it in files:
            self.tree.addTopLevelItem(QTreeWidgetItem(
                [it["name"], disk_analyzer.format_size(it["size"]), it["path"]]
            ))


# ============ DUPLICATES ======================================================

class DupesPage(Page):
    key = "dupes"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Duplicate Finder", "Find identical files wasting space"))

        row = QHBoxLayout()
        self.path_label = QLabel(os.path.expanduser("~"))
        self.path_label.setObjectName("subtitle")
        browse = push("Choose folder…", "secondary"); browse.clicked.connect(self._browse)
        scan = push("Find duplicates"); scan.clicked.connect(self._scan)
        row.addWidget(QLabel("Search in:")); row.addWidget(self.path_label, 1)
        row.addWidget(browse); row.addWidget(scan)
        v.addLayout(row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File", "Size", "Path"])
        v.addWidget(self.tree, 1)

        row2 = QHBoxLayout()
        self.wasted_label = QLabel("Wasted: 0 B"); self.wasted_label.setObjectName("subtitle")
        del_btn = push("Delete selected", "danger"); del_btn.clicked.connect(self._delete)
        row2.addWidget(self.wasted_label); row2.addStretch(); row2.addWidget(del_btn)
        v.addLayout(row2)
        return p

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self.win, "Pick a folder", self.path_label.text())
        if d:
            self.path_label.setText(d)

    def _scan(self):
        self.tree.clear()
        self.run(duplicate_finder.find_duplicates, self._populate,
                 [self.path_label.text()], label="Hashing files")

    def _populate(self, groups: list):
        wasted = duplicate_finder.get_wasted_space(groups)
        self.wasted_label.setText(f"Wasted: {cleaner.format_size(wasted)}  ·  {len(groups)} groups")
        for gi, group in enumerate(groups):
            head = QTreeWidgetItem([f"Group {gi+1} ({len(group)} copies)",
                                    cleaner.format_size(group[0]["size"]), ""])
            self.tree.addTopLevelItem(head)
            for j, f in enumerate(group):
                child = QTreeWidgetItem([f["name"], "", f["path"]])
                child.setFlags(child.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0,
                    Qt.CheckState.Unchecked if j == 0 else Qt.CheckState.Checked)
                head.addChild(child)
            head.setExpanded(True)

    def _delete(self):
        paths = []
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            for j in range(head.childCount()):
                c = head.child(j)
                if c.checkState(0) == Qt.CheckState.Checked:
                    paths.append(c.text(2))
        if not paths:
            return
        if QMessageBox.question(self.win, "Confirm",
                                f"Permanently delete {len(paths)} file(s)?") \
                != QMessageBox.StandardButton.Yes:
            return
        cleaned, errors = duplicate_finder.delete_files(paths)
        QMessageBox.information(self.win, "Done",
            f"Freed {cleaner.format_size(cleaned)}\nErrors: {errors}")
        self._scan()


# ============ STARTUP =========================================================

class StartupPage(Page):
    key = "startup"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Startup Manager", "Control what loads at boot"))

        self.table = table(["Enabled", "Name", "Location", "Command"])
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        refresh = push("Refresh", "secondary"); refresh.clicked.connect(self._load)
        tm = push("Open Task Manager", "secondary")
        tm.clicked.connect(lambda: startup_manager.open_in_task_manager())
        delete = push("Delete entry", "danger"); delete.clicked.connect(self._delete)
        row.addWidget(refresh); row.addWidget(tm); row.addStretch(); row.addWidget(delete)
        v.addLayout(row)

        self._load()
        return p

    def _load(self):
        items = startup_manager.get_startup_items()
        self.table.setSortingEnabled(False)
        try:
            self.table.itemChanged.disconnect(self._toggle)
        except TypeError:
            pass
        self.table.setRowCount(len(items))
        for r, it in enumerate(items):
            self.table.setItem(r, 0, checkable_item(it["enabled"], payload=it))
            self.table.setItem(r, 1, QTableWidgetItem(it["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(it["location"]))
            self.table.setItem(r, 3, QTableWidgetItem(it["command"]))
        self.table.setSortingEnabled(True)
        self.table.itemChanged.connect(self._toggle)

    def _toggle(self, changed_item):
        if changed_item.column() != 0:
            return
        item = changed_item.data(Qt.ItemDataRole.UserRole)
        if item is None:
            return
        enabled = changed_item.checkState() == Qt.CheckState.Checked
        if not startup_manager.set_startup_enabled(item, enabled):
            QMessageBox.warning(self.win, "Startup", f"Could not update '{item['name']}'.")
            self._load()

    def _delete(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        item = it.data(Qt.ItemDataRole.UserRole) if it else None
        if item is None:
            return
        if QMessageBox.question(self.win, "Delete startup entry",
                                f"Remove '{item['name']}'?") \
                != QMessageBox.StandardButton.Yes:
            return
        if startup_manager.delete_startup_item(item):
            self._load()


# ============ UNINSTALLER =====================================================

class UninstallPage(Page):
    key = "uninstall"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Uninstaller", "Remove installed software"))

        self.table = table(["Name", "Version", "Publisher", "Size"])
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        refresh = push("Refresh", "secondary"); refresh.clicked.connect(self._load)
        appwiz = push("Programs and Features", "secondary")
        appwiz.clicked.connect(lambda: uninstaller.open_programs_and_features())
        uninst = push("Uninstall", "danger"); uninst.clicked.connect(self._run_uninstall)
        row.addWidget(refresh); row.addWidget(appwiz); row.addStretch(); row.addWidget(uninst)
        v.addLayout(row)

        self._load()
        return p

    def _load(self):
        apps = uninstaller.get_installed_software()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(apps))
        for r, a in enumerate(apps):
            name_item = QTableWidgetItem(a.get("name", ""))
            name_item.setData(Qt.ItemDataRole.UserRole, a)
            self.table.setItem(r, 0, name_item)
            self.table.setItem(r, 1, QTableWidgetItem(a.get("version", "")))
            self.table.setItem(r, 2, QTableWidgetItem(a.get("publisher", "")))
            self.table.setItem(r, 3, QTableWidgetItem(
                cleaner.format_size(a.get("size", 0))))
        self.table.setSortingEnabled(True)

    def _run_uninstall(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        app = it.data(Qt.ItemDataRole.UserRole) if it else None
        if app is None:
            return
        if QMessageBox.question(self.win, "Uninstall",
                                f"Uninstall '{app['name']}'?") \
                != QMessageBox.StandardButton.Yes:
            return
        ok, msg = uninstaller.uninstall_software(app)
        QMessageBox.information(self.win, "Uninstall", msg)


# ============ UPDATES =========================================================

class UpdatesPage(Page):
    key = "updates"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Software Updates", "Powered by winget"))

        self.table = table(["Name", "ID", "Current", "Available"])
        v.addWidget(self.table, 1)

        self.apps: list = []

        row = QHBoxLayout()
        check = push("Check for updates", "secondary"); check.clicked.connect(self._check)
        upd_sel = push("Update selected"); upd_sel.clicked.connect(self._update_one)
        upd_all = push("Update all"); upd_all.clicked.connect(self._update_all)
        row.addStretch(); row.addWidget(check); row.addWidget(upd_sel); row.addWidget(upd_all)
        v.addLayout(row)
        return p

    def _check(self):
        self.table.setRowCount(0)
        def done(result):
            apps, err = result
            if err:
                QMessageBox.warning(self.win, "winget", err); return
            self.apps = apps
            self.table.setSortingEnabled(False)
            self.table.setRowCount(len(apps))
            for r, a in enumerate(apps):
                name_item = QTableWidgetItem(a["name"])
                name_item.setData(Qt.ItemDataRole.UserRole, a)
                self.table.setItem(r, 0, name_item)
                self.table.setItem(r, 1, QTableWidgetItem(a["id"]))
                self.table.setItem(r, 2, QTableWidgetItem(a["current"]))
                self.table.setItem(r, 3, QTableWidgetItem(a["available"]))
            self.table.setSortingEnabled(True)
        self.run(software_updater.get_upgradable, done, label="Checking winget")

    def _update_one(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        app = it.data(Qt.ItemDataRole.UserRole) if it else None
        if app is None:
            return
        def done(result):
            ok, msg = result
            QMessageBox.information(self.win, "Update", msg if msg else ("OK" if ok else "Failed"))
            self._check()
        self.run(software_updater.upgrade_app, done, app["id"], label="Updating")

    def _update_all(self):
        if not self.apps:
            return
        if QMessageBox.question(self.win, "Update all",
                                f"Update {len(self.apps)} app(s)?") \
                != QMessageBox.StandardButton.Yes:
            return
        def done(results):
            ok = sum(1 for r in results if r["success"])
            QMessageBox.information(self.win, "Done", f"{ok}/{len(results)} succeeded")
            self._check()
        self.run(software_updater.upgrade_all, done, self.apps, label="Updating apps")


# ============ DRIVERS =========================================================

class DriverPage(Page):
    key = "drivers"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Driver Updater", "Check Windows Update for hardware driver updates"))

        warn = QLabel("Checks Audio, Connectivity, Display, and System drivers only. "
                       "Nothing is pre-selected — pick specific ones, and consider a "
                       "restore point first in case a driver causes issues.")
        warn.setObjectName("subtitle")
        warn.setWordWrap(True)
        v.addWidget(warn)

        self.table = table(["", "Driver", "Category", "Provider", "KB", "Size"])
        self.table.setColumnWidth(0, 30)
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        restore = push("Create restore point", "secondary"); restore.clicked.connect(self._restore_point)
        sel_all = push("Select all", "secondary")
        sel_all.clicked.connect(lambda: set_all_checked(self.table, True))
        sel_none = push("Select none", "secondary")
        sel_none.clicked.connect(lambda: set_all_checked(self.table, False))
        scan = push("Check for driver updates", "secondary"); scan.clicked.connect(self._scan)
        install = push("Install selected"); install.clicked.connect(self._install)
        row.addWidget(restore); row.addStretch()
        row.addWidget(sel_all); row.addWidget(sel_none); row.addWidget(scan); row.addWidget(install)
        v.addLayout(row)
        return p

    def _restore_point(self):
        def done(result):
            ok, err = result
            if ok:
                QMessageBox.information(self.win, "Restore point", "Restore point created.")
            else:
                QMessageBox.warning(self.win, "Restore point",
                    f"Could not create a restore point:\n{err}\n\n"
                    "(Windows allows at most one per 24h, and System Restore must be enabled.)")
        self.run(driver_updater.create_restore_point, done, label="Creating restore point")

    def _scan(self):
        self.table.setRowCount(0)
        self.run(driver_updater.scan_driver_updates, self._populate, label="Checking Windows Update")

    def _populate(self, result):
        updates, err = result
        if err:
            QMessageBox.warning(self.win, "Driver updates", err)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(updates))
        for r, d in enumerate(updates):
            self.table.setItem(r, 0, checkable_item(d["selected"], payload=d))
            self.table.setItem(r, 1, QTableWidgetItem(d["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(d["category"]))
            self.table.setItem(r, 3, QTableWidgetItem(d["provider"]))
            self.table.setItem(r, 4, QTableWidgetItem(d["kb"]))
            self.table.setItem(r, 5, QTableWidgetItem(cleaner.format_size(d["size"])))
        self.table.setSortingEnabled(True)
        if not updates and not err:
            self.status.showMessage("No Audio/Connectivity/Display/System driver updates found", 5000)

    def _install(self):
        selected = checked_payloads(self.table)
        if not selected:
            return
        if QMessageBox.question(self.win, "Confirm",
                                f"Download and install {len(selected)} driver update(s)? "
                                "This can require a reboot.") \
                != QMessageBox.StandardButton.Yes:
            return

        def done(result):
            installed, failed, reboot_required, err = result
            msg = f"Installed {installed}\nFailed: {failed}"
            if reboot_required:
                msg += "\n\nA reboot is required to finish installing."
            if err:
                msg += f"\n\n{err}"
            QMessageBox.information(self.win, "Done", msg)
            self._scan()
        self.run(driver_updater.install_driver_updates, done, selected, label="Installing drivers")


# ============ HEALTH ==========================================================

class HealthPage(Page):
    key = "health"

    _COLORS = {"good": "#00d4aa", "warn": "#fdcb6e", "bad": "#ff6b6b"}
    _LABELS = {"good": "● Good", "warn": "● Warn", "bad": "● Issue"}

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Health Check", "Quick system diagnostics"))

        run = push("Run health check")
        run.clicked.connect(self._run_check)
        v.addWidget(run, 0, Qt.AlignmentFlag.AlignLeft)

        self.table = table(["Category", "Check", "Value", "Detail", "Status"])
        v.addWidget(self.table, 1)
        return p

    def _run_check(self):
        self.table.setRowCount(0)
        self.run(health_check.run_health_check, self._populate, label="Running checks")

    def _populate(self, checks: list):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(checks))
        for r, c in enumerate(checks):
            self.table.setItem(r, 0, QTableWidgetItem(c["category"]))
            self.table.setItem(r, 1, QTableWidgetItem(c["name"]))
            self.table.setItem(r, 2, QTableWidgetItem(c["value"]))
            self.table.setItem(r, 3, QTableWidgetItem(c["detail"]))
            status_item = QTableWidgetItem(self._LABELS.get(c["status"], "—"))
            color = self._COLORS.get(c["status"])
            if color:
                status_item.setForeground(QColor(color))
            self.table.setItem(r, 4, status_item)
        self.table.setSortingEnabled(True)


# ============ PROCESSES =======================================================

class ProcessesPage(Page):
    key = "processes"

    def build(self) -> QWidget:
        p = QWidget(); p.setObjectName("page")
        v = QVBoxLayout(p); v.setContentsMargins(28, 26, 28, 26); v.setSpacing(14)
        v.addLayout(header("Processes", "Running processes by memory use"))

        self.table = table(["PID", "Name", "Memory", "CPU %", "Status"])
        v.addWidget(self.table, 1)

        row = QHBoxLayout()
        refresh = push("Refresh", "secondary"); refresh.clicked.connect(self._load)
        kill = push("End process", "danger"); kill.clicked.connect(self._kill)
        row.addStretch(); row.addWidget(refresh); row.addWidget(kill)
        v.addLayout(row)

        self._load()
        return p

    def _load(self):
        procs = health_check.get_background_processes()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(procs))
        for r, proc in enumerate(procs):
            pid_item = QTableWidgetItem(str(proc["pid"]))
            pid_item.setData(Qt.ItemDataRole.UserRole, proc)
            self.table.setItem(r, 0, pid_item)
            self.table.setItem(r, 1, QTableWidgetItem(proc["name"] or ""))
            self.table.setItem(r, 2, QTableWidgetItem(f"{proc['memory_mb']:.1f} MB"))
            self.table.setItem(r, 3, QTableWidgetItem(f"{proc['cpu']:.1f}"))
            self.table.setItem(r, 4, QTableWidgetItem(proc["status"] or ""))
        self.table.setSortingEnabled(True)

    def _kill(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        p = it.data(Qt.ItemDataRole.UserRole) if it else None
        if p is None:
            return
        if QMessageBox.question(self.win, "End process",
                                f"End '{p['name']}' (PID {p['pid']})?") \
                != QMessageBox.StandardButton.Yes:
            return
        if health_check.kill_process(p["pid"]):
            self._load()
        else:
            QMessageBox.warning(self.win, "End process", "Could not end this process.")


PAGE_CLASSES: dict[str, type[Page]] = {
    "dashboard": DashboardPage,
    "cleaner": CleanerPage,
    "browsers": BrowserPage,
    "registry": RegistryPage,
    "disk": DiskPage,
    "dupes": DupesPage,
    "startup": StartupPage,
    "uninstall": UninstallPage,
    "updates": UpdatesPage,
    "drivers": DriverPage,
    "health": HealthPage,
    "processes": ProcessesPage,
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CleanerPro")
        self.resize(1180, 760)
        self.setMinimumSize(960, 640)
        self.setStyleSheet(STYLESHEET)

        self._workers: list[Worker] = []

        # Status bar (and worker plumbing that depends on it) must exist
        # before any page is built — Dashboard's build() runs an initial
        # refresh synchronously, which calls into self._run() immediately.
        self.status = QStatusBar(); self.setStatusBar(self.status)
        self.status.showMessage("Ready")
        self._progress = QProgressBar()
        self._progress.setFixedWidth(140)
        self._progress.setRange(0, 0)  # indeterminate
        self._progress.setTextVisible(False)
        self._progress.hide()
        self.status.addPermanentWidget(self._progress)

        root = QWidget(); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        h.addWidget(self._build_sidebar())
        self.stack = QStackedWidget(); self.stack.setObjectName("page")
        h.addWidget(self.stack, 1)

        self._pages: dict[str, Page] = {}
        for entry in NAV:
            page = PAGE_CLASSES[entry.key](self)
            self._pages[entry.key] = page
            self.stack.addWidget(page.build())

        self._nav_buttons[0].setChecked(True)
        self._switch_to(NAV[0].key)

    # ----- Sidebar -----------------------------------------------------------

    def _build_sidebar(self) -> QWidget:
        side = QWidget(); side.setObjectName("sidebar")
        side.setFixedWidth(220)
        v = QVBoxLayout(side); v.setContentsMargins(0, 18, 0, 18); v.setSpacing(0)

        brand = QLabel("  CleanerPro")
        brand.setStyleSheet("color:#00d4aa; font-size:18px; font-weight:bold; padding:10px 16px;")
        v.addWidget(brand)

        tag = QLabel("  System optimization")
        tag.setObjectName("subtitle")
        tag.setStyleSheet("padding:0 16px 14px 16px;")
        v.addWidget(tag)

        self._nav_buttons: list[QPushButton] = []
        self._nav_group = QButtonGroup(self); self._nav_group.setExclusive(True)
        for i, entry in enumerate(NAV):
            b = QPushButton(f"  {entry.icon}   {entry.label}")
            b.setObjectName("nav_btn")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=entry.key: self._switch_to(k))
            v.addWidget(b)
            self._nav_buttons.append(b)
            self._nav_group.addButton(b, i)

        v.addStretch()
        ver = QLabel(f"  v{__version__}  ·  Admin")
        ver.setObjectName("subtitle"); ver.setStyleSheet("padding:8px 16px;")
        v.addWidget(ver)
        return side

    def _switch_to(self, key: str):
        for i, e in enumerate(NAV):
            if e.key == key:
                self.stack.setCurrentIndex(i)
                self._nav_buttons[i].setChecked(True)
                break

    # ----- Worker plumbing ---------------------------------------------------

    def _run(self, fn, on_done, *args, label="Working…", **kwargs):
        self.status.showMessage(label)
        self._progress.show()
        w = Worker(fn, *args, **kwargs)
        w.progress.connect(lambda msg: self.status.showMessage(f"{label}  {msg}"))
        def _done(result):
            self.status.showMessage("Ready")
            self._progress.hide()
            self._workers.remove(w)
            on_done(result)
        def _fail(msg):
            self.status.showMessage("Ready")
            self._progress.hide()
            self._workers.remove(w)
            QMessageBox.warning(self, "Error", msg)
        w.finished_with.connect(_done)
        w.failed.connect(_fail)
        self._workers.append(w)
        w.start()
