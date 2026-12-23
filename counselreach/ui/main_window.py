"""Apaka Legal Bulk Messenger — Clean 6-Tab Main Window Shell."""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from counselreach import APP_NAME, APP_SHORT_NAME, APP_VERSION
from counselreach.config import get_resource_path
from counselreach.core.campaign_engine import CampaignRunner, recover_interrupted_campaigns
from counselreach.core.database import get_setting, session_scope
from counselreach.core.models import Notification
from counselreach.ui.icons import get_brand_mark, get_icon
from counselreach.ui.pages.activity_logs_page import ActivityLogsPage
from counselreach.ui.pages.campaigns_page import CampaignsPage
from counselreach.ui.pages.contacts_page import ContactsPage
from counselreach.ui.pages.message_studio_page import MessageStudioPage
from counselreach.ui.pages.overview_page import OverviewPage
from counselreach.ui.pages.settings_accounts_page import SettingsAccountsPage
from counselreach.ui.pages.templates_page import TemplatesPage
from counselreach.ui.theme import Colors, Spacing
from counselreach.ui.widgets import SearchInput, make_button, show_toast
from counselreach.ui.wizards.campaign_wizard import CampaignWizard
from counselreach.ui.wizards.import_wizard import ImportExcelWizard


# Clean, balanced 7-tab navigation
NAV_ITEMS = [
    ("overview", "Home", "overview"),
    ("contacts", "Contacts", "contacts"),
    ("studio", "Compose && Preview", "studio"),
    ("templates", "Templates", "templates"),
    ("campaigns", "Campaigns", "campaigns"),
    ("logs", "Logs", "logs"),
    ("settings", "Settings && Accounts", "settings"),
]


class NotificationsDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Notifications")
        self.resize(480, 360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.addWidget(QLabel("<b>Notifications</b>"))
        hdr.addStretch()
        hdr.addWidget(make_button("Mark All Read", on_click=self._mark_all_read))
        lay.addLayout(hdr)

        self.lst = QListWidget()
        self.lst.setWordWrap(True)
        lay.addWidget(self.lst, 1)
        self._load()

    def _load(self) -> None:
        self.lst.clear()
        with session_scope() as session:
            items = session.query(Notification).order_by(Notification.created_at.desc()).limit(50).all()
            if not items:
                self.lst.addItem("No notifications.")
                return
            for n in items:
                prefix = "• " if not n.is_read else ""
                ts = n.created_at.strftime("%Y-%m-%d %H:%M") if n.created_at else ""
                self.lst.addItem(f"{prefix}{n.title}  ({ts})\n{n.message}")

    def _mark_all_read(self) -> None:
        with session_scope() as session:
            session.query(Notification).filter(Notification.is_read == False).update({"is_read": True})  # noqa: E712
        self._load()


class MainWindow(QMainWindow):
    """Simplified 6-tab main window for Apaka Legal Bulk Messenger."""

    campaign_updated = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — v{APP_VERSION}")
        self.resize(1320, 800)
        self.setMinimumSize(1020, 660)

        icon_path = get_resource_path("assets", "counselreach.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        recover_interrupted_campaigns()
        self.runner = CampaignRunner(on_update=lambda cid: self.campaign_updated.emit(cid))
        self.campaign_updated.connect(self._on_campaign_updated)

        self._nav_buttons: Dict[str, QPushButton] = {}
        self._pages: Dict[str, QWidget] = {}
        self._page_titles: Dict[str, str] = {}
        self._wa_queue_state: Dict = {"active": False, "state": "idle"}
        self._last_non_settings_tab: str = "campaigns"

        self._build_ui()
        self._wire_wa_queue_bar()
        self._update_profile_label()
        self._update_notif_badge()
        self.navigate("overview")

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Clean Sidebar ───────────────────────────────────────────────────
        self.sidebar = QFrame()
        sidebar = self.sidebar
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(Spacing.SIDEBAR_WIDTH)
        s_lay = QVBoxLayout(sidebar)
        s_lay.setContentsMargins(12, 18, 12, 16)
        s_lay.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 6, 18)
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(get_brand_mark(30))
        brand_row.addWidget(logo)
        brand_txt = QVBoxLayout()
        brand_txt.setSpacing(0)
        lbl_b = QLabel(APP_SHORT_NAME)
        lbl_b.setObjectName("BrandTitle")
        lbl_sub = QLabel("Bulk Messenger")
        lbl_sub.setObjectName("BrandSubtitle")
        brand_txt.addWidget(lbl_b)
        brand_txt.addWidget(lbl_sub)
        brand_row.addLayout(brand_txt, 1)
        s_lay.addLayout(brand_row)

        for key, label, icon_name in NAV_ITEMS:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavButton")
            btn.setIcon(get_icon(icon_name, color=Colors.TEXT_MUTED, size=16))
            btn.setIconSize(QSize(16, 16))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", "false")
            btn.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self._nav_buttons[key] = btn
            self._page_titles[key] = label
            s_lay.addWidget(btn)

        s_lay.addStretch()

        # Simple quick-action CTA pinned bottom of sidebar
        s_lay.addWidget(
            make_button(
                "WhatsApp QR Login",
                variant="success",
                icon_name="message",
                on_click=self.open_whatsapp_qr,
            )
        )
        root.addWidget(sidebar)

        # ── Right Column ────────────────────────────────────────────────────
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(0, 0, 0, 0)
        r_lay.setSpacing(0)

        self.top_header = QFrame()
        header = self.top_header
        header.setObjectName("TopHeader")
        header.setFixedHeight(Spacing.HEADER_HEIGHT)
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(24, 0, 20, 0)
        h_lay.setSpacing(14)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self.lbl_breadcrumb = QLabel(APP_NAME)
        self.lbl_breadcrumb.setObjectName("BreadcrumbLabel")
        self.lbl_page_title = QLabel("Home")
        self.lbl_page_title.setObjectName("PageTitle")
        title_col.addWidget(self.lbl_breadcrumb)
        title_col.addWidget(self.lbl_page_title)
        h_lay.addLayout(title_col)
        h_lay.addStretch()

        self.txt_global_search = SearchInput("Search contacts…")
        self.txt_global_search.setFixedWidth(230)
        self.txt_global_search.returnPressed.connect(self._on_global_search)
        h_lay.addWidget(self.txt_global_search)

        self.btn_notif = make_button("", variant="ghost", icon_name="bell", tooltip="Notifications", on_click=self._open_notifications)
        h_lay.addWidget(self.btn_notif)

        self.btn_profile = QPushButton("Admin")
        self.btn_profile.setIcon(get_icon("user", color=Colors.TEXT_SECONDARY, size=15))
        self.btn_profile.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_profile.setStyleSheet(
            f"background: {Colors.BG_SUBTLE}; border: 1px solid {Colors.BORDER}; border-radius: 6px; padding: 5px 11px; font-weight: 600;"
        )
        profile_menu = QMenu(self)
        act_set = QAction("Settings & Accounts", self)
        act_set.triggered.connect(lambda: self.navigate("settings"))
        act_qr = QAction("WhatsApp QR Login", self)
        act_qr.triggered.connect(self.open_whatsapp_qr)
        act_quit = QAction("Exit", self)
        act_quit.triggered.connect(self.close)
        profile_menu.addAction(act_qr)
        profile_menu.addAction(act_set)
        profile_menu.addSeparator()
        profile_menu.addAction(act_quit)
        self.btn_profile.setMenu(profile_menu)
        h_lay.addWidget(self.btn_profile)
        r_lay.addWidget(header)

        # Stacked 6 pages
        self.stack = QStackedWidget()
        self._pages["overview"] = OverviewPage(
            on_navigate=self.navigate,
            on_import_excel=lambda: self.open_import_wizard(None),
            on_new_campaign=lambda: self.open_campaign_wizard(None),
        )
        self._pages["contacts"] = ContactsPage(on_import_excel=lambda: self.open_import_wizard(None))
        self._pages["studio"] = MessageStudioPage(on_open_wa_web=self.open_wa_chat_link)
        self._pages["templates"] = TemplatesPage()
        self._pages["campaigns"] = CampaignsPage(
            runner=self.runner,
            on_new_campaign=lambda: self.open_campaign_wizard(None),
            on_open_wa_queue=self.open_wa_campaign_queue,
        )
        self._pages["logs"] = ActivityLogsPage()
        self._pages["settings"] = SettingsAccountsPage(on_profile_changed=self._update_profile_label)

        for key, _label, _ic in NAV_ITEMS:
            self.stack.addWidget(self._pages[key])

        r_lay.addWidget(self.stack, 1)

        # Persistent global WA Queue Bar (visible across all 7 tabs when queue is active)
        self.wa_bar = QFrame()
        self.wa_bar.setObjectName("WaGlobalBar")
        self.wa_bar.setVisible(False)
        self.wa_bar.setStyleSheet(
            f"#WaGlobalBar {{ background-color: {Colors.BG_SURFACE}; border-top: 1px solid {Colors.BORDER_STRONG}; }}"
        )
        wb_lay = QHBoxLayout(self.wa_bar)
        wb_lay.setContentsMargins(20, 9, 20, 9)
        wb_lay.setSpacing(12)
        self.lbl_wa_bar = QLabel("")
        self.lbl_wa_bar.setStyleSheet(f"font-size: 13px; color: {Colors.TEXT_PRIMARY};")
        wb_lay.addWidget(self.lbl_wa_bar, 1)
        self.btn_wa_bar_action = make_button("Open Ready Chat", variant="success", icon_name="message", on_click=self._on_wa_bar_action)
        self.btn_wa_bar_view = make_button("Show WA Tab", variant="ghost", on_click=self._show_wa_tab_only)
        self.btn_wa_bar_stop = make_button("Stop", variant="danger-soft", icon_name="stop", on_click=self._stop_wa_queue_from_bar)
        wb_lay.addWidget(self.btn_wa_bar_action)
        wb_lay.addWidget(self.btn_wa_bar_view)
        wb_lay.addWidget(self.btn_wa_bar_stop)
        r_lay.addWidget(self.wa_bar)

        root.addWidget(right, 1)

    def navigate(self, key: str) -> None:
        if key not in self._pages:
            return
        self.stack.setCurrentWidget(self._pages[key])
        title = self._page_titles[key].replace("&&", "&")
        self.lbl_page_title.setText(title)
        self.lbl_breadcrumb.setText(f"{APP_NAME}  /  {title}")

        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.setProperty("active", "true" if active else "false")
            icon_name = next((ic for ik, _l, ic in NAV_ITEMS if ik == k), "file")
            btn.setIcon(get_icon(icon_name, color=Colors.PRIMARY if active else Colors.TEXT_MUTED, size=16))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if key != "settings":
            self._last_non_settings_tab = key
        page = self._pages[key]
        if hasattr(page, "refresh"):
            page.refresh()  # type: ignore[attr-defined]
        self._update_notif_badge()

    def _wire_wa_queue_bar(self) -> None:
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.wa_web.queue_state_changed.connect(self._on_wa_queue_state)
        sp.wa_web.focus_mode_changed.connect(self._set_wa_focus_mode)
        # Smart app-wide Enter/Return shortcuts (only fires when WA bar is GREEN/Ready and not typing in an input)
        for key_name in ("Return", "Enter"):
            sc = QShortcut(QKeySequence(key_name), self)
            sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
            sc.activated.connect(self._on_global_enter)

    def _set_wa_focus_mode(self, enabled: bool) -> None:
        """Give WhatsApp Web nearly 100% of the window while sending a WA Web queue."""
        self.sidebar.setVisible(not enabled)
        self.top_header.setVisible(not enabled)
        if enabled:
            self.wa_bar.setVisible(False)
        elif self._wa_queue_state.get("active"):
            self.wa_bar.setVisible(True)

    def _is_typing_focus(self) -> bool:
        fw = QApplication.focusWidget()
        if fw is None:
            return False
        if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox)):
            return True
        cls_name = fw.__class__.__name__.lower()
        return "webengine" in cls_name or "renderwidget" in cls_name

    def _on_global_enter(self) -> None:
        if self._wa_queue_state.get("state") != "ready":
            return
        if self._is_typing_focus():
            return
        self._on_wa_bar_action()

    def _on_wa_queue_state(self, st: dict) -> None:
        prev_state = self._wa_queue_state.get("state")
        self._wa_queue_state = st
        if not st.get("active"):
            self.wa_bar.setVisible(False)
            return
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        if getattr(sp.wa_web, "_focus_mode", False):
            self.wa_bar.setVisible(False)
            return
        self.wa_bar.setVisible(True)
        state = st.get("state", "idle")
        name = st.get("name", "")
        phone = st.get("phone", "")
        rem = int(st.get("remaining_sec", 0))
        cnt = int(st.get("remaining_count", 0))
        mm, ss = divmod(rem, 60)

        if state == "ready":
            self.wa_bar.setStyleSheet(
                f"#WaGlobalBar {{ background-color: {Colors.WHATSAPP_BG}; border-top: 2px solid {Colors.WHATSAPP}; }}"
            )
            self.lbl_wa_bar.setText(
                f"<b>WhatsApp Ready!</b>  Next: <b>{name}</b> ({phone}) · {cnt} remaining — <b>Press Enter</b> to open chat"
            )
            self.btn_wa_bar_action.setText(" Open Chat (Enter)")
            self.btn_wa_bar_action.setEnabled(True)
        elif state == "open":
            self.wa_bar.setStyleSheet(
                f"#WaGlobalBar {{ background-color: {Colors.INFO_BG}; border-top: 2px solid {Colors.PRIMARY}; }}"
            )
            self.lbl_wa_bar.setText(
                f"<b>Chat Open:</b> {name} ({phone}) — Press Send in WhatsApp Web, then click <b>Mark Sent & Start Break</b>"
            )
            self.btn_wa_bar_action.setText(" Mark Sent && Break")
            self.btn_wa_bar_action.setEnabled(True)
        else:  # waiting
            pause_txt = " (Paused)" if st.get("paused") else ""
            self.wa_bar.setStyleSheet(
                f"#WaGlobalBar {{ background-color: {Colors.BG_SURFACE}; border-top: 1px solid {Colors.BORDER_STRONG}; }}"
            )
            self.lbl_wa_bar.setText(
                f"<b>WA Queue Running{pause_txt}:</b>  Next chat <b>{name}</b> ready in <b>{mm:02d}:{ss:02d}</b>  ·  {cnt} remaining"
            )
            self.btn_wa_bar_action.setText(f" Waiting ({mm:02d}:{ss:02d})")
            self.btn_wa_bar_action.setEnabled(False)

    def _on_wa_bar_action(self) -> None:
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        state = self._wa_queue_state.get("state")
        if state == "ready":
            # Open the pre-filled chat in WA Web and switch so user presses Enter to actually send
            if sp.wa_web.trigger_open_ready():
                self.navigate("settings")
                sp.tabs.setCurrentIndex(0)
        elif state == "open":
            sp.wa_web._mark_sent_and_wait()
            # Return smoothly to user's working tab while the random break ticks silently!
            if self._wa_queue_state.get("state") == "waiting":
                self.navigate(self._last_non_settings_tab)

    def _show_wa_tab_only(self) -> None:
        self.navigate("settings")
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.tabs.setCurrentIndex(0)

    def _stop_wa_queue_from_bar(self) -> None:
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.wa_web.stop_queue()

    def open_whatsapp_qr(self) -> None:
        self.navigate("settings")
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.open_whatsapp_qr_tab()

    def open_wa_chat_link(self, phone_e164: str, text: str) -> None:
        self.navigate("settings")
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.tabs.setCurrentIndex(0)
        sp.wa_web.open_chat_link(phone_e164, text)

    def open_wa_campaign_queue(self, campaign_id: int) -> None:
        self.navigate("settings")
        sp: SettingsAccountsPage = self._pages["settings"]  # type: ignore[assignment]
        sp.open_wa_campaign_queue(campaign_id)

    def _update_profile_label(self) -> None:
        self.btn_profile.setText(get_setting("profile_name", "Admin") or "Admin")

    def _update_notif_badge(self) -> None:
        with session_scope() as session:
            unread = session.query(Notification).filter(Notification.is_read == False).count()  # noqa: E712
        self.btn_notif.setText(f" {unread}" if unread > 0 else "")
        self.btn_notif.setIcon(get_icon("bell", color=Colors.PRIMARY if unread > 0 else Colors.TEXT_SECONDARY, size=16))

    def _open_notifications(self) -> None:
        NotificationsDialog(self).exec()
        self._update_notif_badge()

    def _on_global_search(self) -> None:
        q = self.txt_global_search.text().strip()
        self.navigate("contacts")
        self._pages["contacts"].txt_search.setText(q)  # type: ignore[attr-defined]

    def open_import_wizard(self, preselected_list_id: Optional[int] = None) -> None:
        if ImportExcelWizard(self, preselected_list_id=preselected_list_id).exec():
            self.navigate("contacts")
            self._pages["overview"].refresh()  # type: ignore[attr-defined]

    def open_campaign_wizard(self, preselected_list_id: Optional[int] = None) -> None:
        dlg = CampaignWizard(self, preselected_list_id=preselected_list_id)
        if dlg.exec() and dlg.created_campaign_id is not None:
            cid = dlg.created_campaign_id
            if getattr(dlg, "launch_wa_web_queue", False):
                if dlg.launch_immediately:
                    self.runner.start(cid)
                # Keep WhatsApp Web OPEN while Emails run side-by-side in the background!
                # Each recipient's personalized message pre-fills in the chat ready for your real Enter press.
                self.open_wa_campaign_queue(cid)
                show_toast(self, "Email running side-by-side! WA chat pre-filled — just press Enter to send; next break starts automatically.", "success")
                return
            if dlg.launch_immediately:
                self.runner.start(cid)
                show_toast(self, "Campaign started!", "success")
            else:
                show_toast(self, "Campaign saved.", "info")
            self.navigate("campaigns")
            self._pages["campaigns"].select_campaign(cid)  # type: ignore[attr-defined]

    def _on_campaign_updated(self, _cid: int) -> None:
        if self.stack.currentWidget() is self._pages["overview"]:
            self._pages["overview"].refresh()  # type: ignore[attr-defined]
        self._update_notif_badge()
