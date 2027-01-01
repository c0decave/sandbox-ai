"""The windows of sandbox-ai-app (PySide6): the names of the ui_*.py modules (the pages, the dialogs, the main window),
which hold the code (code maintenance of 0.2.83: one module of 16000 lines became these), under the names they had here."""
# ruff: noqa: F401 - ui.NAME is how callers and tests name all of these: its imports are its names, used or not
from __future__ import annotations

import contextlib
import functools
import inspect
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import sys
import textwrap
import time
import weakref

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QProcess, QRect, QSize, QStringListModel, Qt, QTimer, Signal, qVersion
from PySide6.QtGui import QAction, QActionGroup, QBrush, QCloseEvent, QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
    QPlainTextEdit, QProgressBar,
    QPushButton,
    QDockWidget, QFrame, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QSystemTrayIcon, QTabBar,
    QTabWidget, QToolButton, QTreeView, QVBoxLayout, QWidget,
)

from . import l10n
from . import agents_live_view, applog, backend, button_icons, i18n, notifications, stop_keep, terminal, theme, widgets
from . import unlock_offer, why_view
from . import limits_text
from .usage_view import UsageIndicator
from . import ask_choice as AC  # (each row of the Sandboxes tree: not imported again per row)
from .decide_field import DecideField as DecideFieldType  # (--decide's drop-downs: OptionsForm.values)
from . import bridges as BR
from .files import printable, printable_text
from .host_choice import HostFollow, follow_note, on_host, valid_host
from .name_fields import NameField
from .state import choose_folder
from .i18n import N_, tr
from .lazy import lazy, lazy_module
from .short_notices import short_notice
from . import mcp_fields as MF
from . import remote_chooser as RC
from .board_view import BoardPage, HostCombo
from . import copying, dock_fold, drafts, help_view, host_shell, labels, minimized, short_notices, storage_hosts
from . import device_picker as DP
from .prerequisites import Prerequisites
from . import prerequisites as PREREQ
from .session_start import SessionStart, StartTab
from . import board_follow, start_link
from .start_link import CommandEdit, StartLink, ViewSwitch
from . import presets as PR
from . import project_trust as PT
from .state import State, scrub_arguments
from .pages import ApprovalsPage, StatisticsPage
from .reviews import REVIEW_PATHS, home_review, restorable_paths, review_refusal
from .session_components import SessionComponents
from .start_tree import (
    ID_ROLE, KEY_ROLE, KIND_ROLE, ORPHANS, SearchEdit, StartTree, id_host, orphans, owners, related, row_id,
)
from . import wizard_llm as WL
from .widgets import (
    MONO, AsyncCommand, MessageText, ago, StartControls, ThreadCall, append_rows, ask_first, background, busy, confirm,
    explanation, fill, find_row, fit_columns, flow, inform, key_text, local_time, outcome, plain_label, report_each,
    row_key, run_each, safe_tooltip, selected, selected_rows, set_enabled, several, show_text, table, warn, shown_as_text,
    tame_combos, working,
)

# Pages made after the first paint: their modules load when the page is first made (lazy.py), not with the window.
lazy(globals(), "ActivityPage", ".activity_page")
lazy(globals(), "TrafficPage", ".traffic_page")
lazy(globals(), "HostsPage", ".hosts_page")
lazy(globals(), "KitsPage", ".kits_page")
lazy(globals(), "FilesPage", ".files_page")
lazy(globals(), "CredentialsPage", ".credentials_page")
lazy(globals(), "ImagesPage", ".images_page")
lazy(globals(), "PromptsPage", ".prompts_page")
lazy(globals(), "McpCopyDialog", ".mcp_copy_view")
lazy(globals(), "copy_question", ".mcp_copy_view")

# The names of the modules that hold the code, under the names they had in this module.
from .ui_common import alive, buddy, LOCAL, report, same_folder, set_accessible, STATE_WAIT  # noqa: F401
from .ui_options import (  # noqa: F401
    DeviceField, GROUP_TITLES, ListField, MountRow, MountRows, MultiChoice, NoteLabel, OptionLabel, OptionsForm,
    PathField, PROJECTS_KEPT, RulesField, service_line, TOR_BROWSER_TIP, TOR_BROWSER_WHY, without_file_values,
)
from .ui_launch import LaunchPage  # noqa: F401
from .ui_dialogs import (  # noqa: F401
    AddedList, blocked_copy, by_address, CATALOG_CHOICE, COPY_CHOICE, DEVICE_EXAMPLE, DeviceDialog, DNS_ONLY_NOTE, first_few,
    given_network, HELPER_TITLES, limit_texts, LimitsDialog, LiveMcpDialog, metadata_risks, NetworkDialog, ResumeDialog, SHOWN_PER_KIND,
    size_text, workspace_label, WorkspaceDialog,
)
from .ui_sessions_data import (  # noqa: F401
    ACTION_TITLES, ACTIVE_STATES, ASKS_SUPERVISOR, attach_fix, attach_why_of,
    DAMAGED_FOLDER, DAMAGED_MOST, damaged_folders, damaged_lines, remove_damaged, BELONGS_HELP, BULK_ACTIONS, bytes_text,
    CUT_CHOICES, CUT_STATES, DEMO_PORT, detail_lines, EMERGENCY_HELP, EMERGENCY_KEYS, ENDED_BY, ENDED_COLUMN,
    ENDED_STATES, gc_lines, gc_pending_lines, GROUPS_KEPT, HIDDEN_EVERY, history_details, history_time, HOME_KINDS,
    IMAGE_GROUPS, KIND_TITLES, kinds_text, log_instance_changes, NO_AGENT, ORPHANED_WHY, ORPHANS_HELP, OUTDATED_ASKED,
    OUTDATED_EVERY_SECONDS, OUTDATED_FIRST_SECONDS, OUTDATED_READ_EVERY, PART_TITLES, REMOTE_BACKOFF,
    REMOTE_SECONDS, REMOTE_SHOWN_SECONDS, REMOTE_WAIT, running_session, SESSION_ACTIONS, START_NAME, started_agent,
    starting_fix,
    STATE_TITLES, STOP_ALL_STATES, STOP_WAIT, storage_cell, STORAGE_EVERY_SECONDS, STORAGE_FIRST_SECONDS,
    storage_notice, storage_of, storage_tip, TERMINAL_ACTIONS, terminal_of, UPDATE_ANNOUNCED, UPDATE_EVERY_SECONDS,
    usage_lines, USAGE_PARTS,
)
from .ui_sessions_live import net_said, SessionLiveMixin, start_of_plan  # noqa: F401
from .ui_sessions_actions import (  # noqa: F401
    ask_artex_data, has_artex, NO_KEEP_ORPHAN, orphan_resumable, SessionActionsMixin,
)
from .ui_sessions_tools import orphan_mark, BROWSER_COMING_SECONDS, ORPHANS_TOLD, ORPHANS_TOLD_KEEP, SessionToolsMixin  # noqa: F401
from .ui_shell import (  # noqa: F401
    ACTIVE_TAB_STATES, AUTO_CLOSE_MS, BUILD_ORDER, CLOSED_AT_FIRST, COMPACT_NAV_WIDTH, DOCKS, escape_closes,
    FIRST_PAGES, FOLLOWERS, HISTORY_KEPT, InputWatch, instance_entry, KeepFocusOnActivation, KnownProjects,
    PROJECT_STATE_ACTIONS, StateIcon,
    LAZY_BUSY, LAZY_FALLBACK, LAZY_PATIENCE, LAZY_QUIET, LAZY_START, LAZY_STEP, MAIN_MIN_HEIGHT, MAIN_MIN_WIDTH,
    make_llm_page, make_monitor_page, make_team_page, MENU_LOGO_PX, menu_text, middle, NARROW_NAV_WIDTH,
    NAV_MAX_WIDTH, NAV_WIDTH, NOTIFY_AT_ONCE, OWN_START_WINDOW, PAGE_MIN_HEIGHT, PAGE_MIN_WIDTH, PAGES, PageScroll,
    PageStack, PanelDock, parts_of_starts, project_entry, PROJECT_PAGES, PROJECT_SOURCES, PROJECT_STATE_MEANINGS,
    PROJECT_STATES, PROJECT_TAB_DEFAULT, PROJECT_TAB_PAGES, PROJECT_WARNINGS, ProjectBar, ProjectTabs, QUIT_WAIT,
    SCROLL_MIN_HEIGHT, SCROLL_MIN_WIDTH, SECTION_ROLE, SECTIONS, SESSION_GRACE, SHORTCUT_PAGES, SHOW_ME_SECONDS,
    SideButtons, START_MESSAGE_MS, START_VIEWS, STATE_COLORS, STATUS_ABOUT, tab_entry, TRAY_WAIT, UNSCROLLED_PAGES,
    USAGE_START_MS, VIDEO_PROBE_SECONDS, VIEW_OF, VIEW_TITLES,
)
from .ui_sessions import SandboxesPage  # noqa: F401
from .ui_connections import (  # noqa: F401
    CAPTURE_EXPORTS, CONNECTIONS_LIMIT, ConnectionsPage, EXPORTS, FILTER_PAUSE, log_run, log_summary_lines,
    matching_record, METHODS, OUTCOMES, PaneSplit, record_seconds, REMOTE_LOG_SECONDS, SEARCH_MARKS_MOST, UDP_EXPORTS,
    utf16_offsets,
)
from .ui_mcp import (  # noqa: F401
    AddServerDialog, AttachServerDialog, McpPage, McpStartDialog, running, table_menu, TOKEN_NOT_SET,
)
from .ui_system import (  # noqa: F401
    guide_module, PRIVACY_COLUMNS, privacy_rows, PrivacyDialog, PrivacyResults, risk_text, Spotlight, SystemPage,
)
from .ui_window_notices import WindowNoticesMixin  # noqa: F401
from .ui_window_life import WindowLifeMixin  # noqa: F401
from .ui_window_projects import OPERATOR_START_SECONDS, WindowProjectsMixin  # noqa: F401
from .ui_window_chrome import QUIT_KEYS, QUIT_KEYS_TERMINALS, README_URL, WindowChromeMixin  # noqa: F401
from .ui_window import MainWindow  # noqa: F401
