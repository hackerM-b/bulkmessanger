"""Embedded WhatsApp Web QR Login widget with persistent profile and assisted queue.

- Scan the WhatsApp Web QR code once; session persists in %LOCALAPPDATA%\\ApakaLegalBulkMessenger\\wa_web_profile.
- Supports an assisted Campaign Queue using official https://web.whatsapp.com/send?phone=...&text=... links
  with a configurable random break (e.g., 1–2 min or 1–5 min) and live countdown timer between chats.
- Clearly warns that automated/bulk WhatsApp Web sending is unofficial and cannot guarantee protection
  against Meta account restrictions or bans.
"""

from __future__ import annotations

import logging
import os
import random
import shutil
import sys
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QMimeData, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from counselreach.config import get_wa_web_profile_dir, open_path_in_file_manager
from counselreach.core.campaign_engine import get_campaign_stats
from counselreach.core.database import get_setting, log_activity, session_scope
from counselreach.core.models import Attachment, Campaign, CampaignRecipient
from counselreach.core.personalization import render_template
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import Banner, Card, StatusBadge, confirm_action, make_button, show_toast

logger = logging.getLogger(__name__)

WHATSAPP_WEB_URL = "https://web.whatsapp.com/"


class WhatsAppWebWidget(QWidget):
    """Persistent WhatsApp Web QR login & assisted paced campaign queue."""

    queue_state_changed = Signal(dict)
    focus_mode_changed = Signal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._web_view = None
        self._profile = None
        self._page = None
        self._focus_mode: bool = False

        # Assisted queue state
        self._campaign_id: Optional[int] = None
        self._campaign_name: str = ""
        self._wa_body_tpl: str = ""
        self._attachment_paths: List[str] = []
        self._queue: List[Dict] = []
        self._current_item: Optional[Dict] = None
        self._chat_loaded_ready: bool = False
        self._advance_scheduled: bool = False
        self._remaining_sec: int = 0
        self._timer_paused: bool = False

        self._countdown = QTimer(self)
        self._countdown.setInterval(1000)
        self._countdown.timeout.connect(self._on_tick)

        self._build_ui()

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.banner_risk = Banner(
            "Important Risk Notice: WhatsApp Web QR sending is unofficial — using random 1–5 min pauses helps "
            "avoid sudden bursts, but CANNOT guarantee Meta won't restrict or ban your number if recipients report "
            "messages or Meta detects bulk patterns. Official Cloud API is the only policy-compliant bulk method.",
            variant="warning",
        )
        lay.addWidget(self.banner_risk)

        # Toolbar
        self._toolbar_wrap = QWidget()
        tb = QHBoxLayout(self._toolbar_wrap)
        tb.setContentsMargins(0, 0, 0, 0)
        tb.setSpacing(8)
        self.lbl_status = QLabel("Scan the QR code with WhatsApp on your phone (Linked Devices → Link a device).")
        self.lbl_status.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 12px;")
        self.lbl_status.setWordWrap(True)
        tb.addWidget(self.lbl_status, 1)
        self.btn_fullscreen = make_button("Full Screen WA", icon_name="eye", on_click=lambda: self.set_focus_mode(not self._focus_mode))
        tb.addWidget(self.btn_fullscreen)
        tb.addWidget(make_button("Load / Refresh QR", icon_name="refresh", on_click=self.load_whatsapp_web))
        tb.addWidget(make_button("Open in Browser", icon_name="link", on_click=lambda: webbrowser.open(WHATSAPP_WEB_URL)))
        tb.addWidget(make_button("Logout Session", variant="danger-soft", icon_name="ban", on_click=self._clear_session))
        lay.addWidget(self._toolbar_wrap)

        # Compact single-strip Campaign Queue Bar (visible when a campaign queue is loaded)
        self.queue_card = Card(padding=10, spacing=6)
        self.queue_card.setVisible(False)
        q_row = QHBoxLayout()
        q_row.setSpacing(8)
        self.lbl_queue_info = QLabel("<b>Queue:</b> Ready")
        self.lbl_queue_info.setWordWrap(True)
        q_row.addWidget(self.lbl_queue_info, 1)
        self.lbl_email_progress = StatusBadge("Email: —", "email")
        q_row.addWidget(self.lbl_email_progress)
        self.badge_countdown = StatusBadge("Ready", "whatsapp")
        q_row.addWidget(self.badge_countdown)
        self.queue_card.body_layout.addLayout(q_row)

        q_btns = QHBoxLayout()
        q_btns.setSpacing(6)
        self.btn_open_next = make_button("Open Next", variant="primary", icon_name="message", on_click=self._open_next_chat)
        self.btn_mark_sent = make_button("Start Break", variant="success", icon_name="check-circle", on_click=self._mark_sent_and_wait)
        self.btn_copy_files = make_button("Copy File (Ctrl+V)", icon_name="copy", tooltip="Copies campaign attachments so you can press Ctrl+V inside WhatsApp Web", on_click=self._copy_attachments_to_clipboard)
        self.btn_open_files = make_button("Files Folder", icon_name="folder", tooltip="Open folder containing campaign attachments to drag & drop", on_click=self._open_attachments_folder)
        self.btn_open_browser = make_button("Browser", icon_name="link", tooltip="Open this exact chat link in Chrome/Edge to verify", on_click=self._open_current_in_browser)
        self.btn_copy_files.setVisible(False)
        self.btn_open_files.setVisible(False)
        self.btn_skip = make_button("Skip", on_click=self._skip_current)
        self.btn_pause_q = make_button("Pause", icon_name="pause", on_click=self._toggle_pause_timer)
        self.btn_stop_q = make_button("Stop", variant="danger-soft", icon_name="stop", on_click=self.stop_queue)
        self.btn_exit_fs = make_button("Exit Full Screen", variant="ghost", on_click=lambda: self.set_focus_mode(False))
        self.btn_exit_fs.setVisible(False)
        for b in (
            self.btn_open_next, self.btn_mark_sent, self.btn_copy_files, self.btn_open_files,
            self.btn_open_browser, self.btn_skip, self.btn_pause_q, self.btn_stop_q,
        ):
            b.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            q_btns.addWidget(b)
        q_btns.addStretch()
        q_btns.addWidget(self.btn_exit_fs)
        self.queue_card.body_layout.addLayout(q_btns)
        lay.addWidget(self.queue_card)

        # Live poll timer to update side-by-side Email progress inside WA Web screen
        self._email_poll = QTimer(self)
        self._email_poll.setInterval(2000)
        self._email_poll.timeout.connect(self._update_email_badge)

        self._container = Card(padding=2, spacing=0)
        self._container.setMinimumHeight(420)
        self._container_lay = self._container.body_layout

        self._placeholder = QLabel(
            "Click 'Load / Refresh QR' to open WhatsApp Web inside the app and scan the QR code.\n\n"
            "Your login session is saved securely on this computer so you only need to scan once."
        )
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._placeholder.setWordWrap(True)
        self._placeholder.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 13px; padding: 36px;")
        self._container_lay.addWidget(self._placeholder)
        lay.addWidget(self._container, 1)

    def _ensure_webview(self) -> bool:
        if self._web_view is not None:
            return True
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            self._placeholder.setText("Embedded WhatsApp Web is disabled in offscreen test mode.")
            return False
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
            from PySide6.QtWebEngineWidgets import QWebEngineView

            profile_dir = str(get_wa_web_profile_dir())
            self._profile = QWebEngineProfile("ApakaLegalWhatsAppWeb", self)
            self._profile.setPersistentStoragePath(profile_dir)
            self._profile.setCachePath(profile_dir)
            self._profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
            # Keep QtWebEngine's native Chromium user agent (no stale hardcoded Chrome version)
            self._page = QWebEnginePage(self._profile, self)
            self._web_view = QWebEngineView(self)
            self._web_view.setPage(self._page)
            self._web_view.setMinimumHeight(420)
            self._web_view.loadFinished.connect(self._on_load_finished)
            self._web_view.installEventFilter(self)
            # Watch QtWebEngine's internal focus proxy child widget so real Enter is detected reliably
            QTimer.singleShot(500, self._attach_webview_filter)

            self._placeholder.setVisible(False)
            self._container_lay.addWidget(self._web_view)
            return True
        except Exception as exc:
            logger.warning("QtWebEngine unavailable: %s", exc)
            self._placeholder.setText(
                f"Embedded WhatsApp Web could not be initialized on this system ({exc}).\n\n"
                "You can still click 'Open in Browser' above to use WhatsApp Web in Chrome/Edge."
            )
            return False

    def _attach_webview_filter(self) -> None:
        """Install a read-only eventFilter on QtWebEngine's child widgets to observe the user's real Enter."""
        if self._web_view is None:
            return
        for child in self._web_view.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        """Observe real Enter key inside WA Web WITHOUT blocking or injecting any keystroke.

        After the user physically presses Enter to send, schedules marking the recipient
        sent and starting the random break timer automatically (no F9 needed!).
        """
        if event.type() == QEvent.Type.ChildAdded and self._web_view is not None and obj is self._web_view:
            QTimer.singleShot(100, self._attach_webview_filter)
        elif (
            event.type() == QEvent.Type.KeyPress
            and self._current_item is not None
            and self._chat_loaded_ready
            and not self._advance_scheduled
        ):
            key = event.key()
            mods = event.modifiers()
            is_plain_enter = key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & Qt.KeyboardModifier.ShiftModifier)
            if is_plain_enter:
                self._advance_scheduled = True
                # Never block or alter the user's real Enter — let WhatsApp Web handle sending normally!
                QTimer.singleShot(1200, self._mark_sent_and_wait)
        return super().eventFilter(obj, event)

    def _on_load_finished(self, ok: bool) -> None:
        if ok:
            self._attach_webview_filter()
            if self._current_item is not None and self._web_view is not None:
                self._chat_loaded_ready = True
                self._advance_scheduled = False
                self.lbl_status.setText(
                    f"READY for {self._current_item['name']} — just press Enter to send! Next break timer starts automatically."
                )
                self._web_view.setFocus()
            else:
                self.lbl_status.setText("WhatsApp Web ready — scan QR once to stay signed in.")
        else:
            self.lbl_status.setText("Could not load WhatsApp Web. Check your internet connection and retry.")

    def load_whatsapp_web(self) -> None:
        if not self._ensure_webview():
            return
        assert self._web_view is not None
        self.lbl_status.setText("Loading WhatsApp Web…")
        self._web_view.load(QUrl(WHATSAPP_WEB_URL))

    @staticmethod
    def normalize_wa_digits(phone: str) -> str:
        """Normalize phone number into clean WhatsApp international digits (no +, spaces, or leading 0)."""
        digits = "".join(ch for ch in (phone or "") if ch.isdigit())
        # Strip international exit prefix 00
        if digits.startswith("00"):
            digits = digits[2:]
        # Strip trunk leading zero(s) for 11-digit local numbers like 09876543210
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        # Prepend default country code (91 for IN) if still a 10-digit local number
        if len(digits) == 10:
            region = (get_setting("default_country_code", "IN") or "IN").upper()
            if region == "IN":
                digits = "91" + digits
            elif region in ("US", "CA"):
                digits = "1" + digits
        return digits

    def build_wa_send_url(self, phone: str, text: str) -> QUrl:
        """Build the official WhatsApp Web send URL with exact StrictMode encoding."""
        digits = self.normalize_wa_digits(phone)
        encoded = urllib.parse.quote(text or "", safe="")
        url_str = f"https://web.whatsapp.com/send/?phone={digits}&text={encoded}&type=phone_number&app_absent=0"
        return QUrl(url_str, QUrl.ParsingMode.StrictMode)

    def _open_current_in_browser(self) -> None:
        if not self._current_item:
            webbrowser.open(WHATSAPP_WEB_URL)
            return
        text, _ = render_template(self._wa_body_tpl, self._current_item["merge_data"], is_html=False)
        qurl = self.build_wa_send_url(self._current_item["phone"], text)
        webbrowser.open(bytes(qurl.toEncoded()).decode("ascii"))

    def open_chat_link(self, phone_e164: str, text: str) -> bool:
        """Open a pre-filled WhatsApp Web send link for review & manual send."""
        digits = self.normalize_wa_digits(phone_e164)
        if not digits or len(digits) < 11:
            QMessageBox.warning(
                self,
                "Invalid Phone",
                f"Phone number '{phone_e164}' looks invalid or missing country code (expected e.g. +919876543210).",
            )
            return False
        qurl = self.build_wa_send_url(phone_e164, text)
        if self._ensure_webview() and self._web_view is not None:
            self._web_view.load(qurl)
            return True
        webbrowser.open(bytes(qurl.toEncoded()).decode("ascii"))
        return True

    # ── Assisted Campaign Queue ─────────────────────────────────────────────
    def load_campaign_queue(self, campaign_id: int) -> None:
        """Load pending WhatsApp recipients from a campaign into the assisted QR queue."""
        self._countdown.stop()
        self._remaining_sec = 0
        self._timer_paused = False
        self._current_item = None

        with session_scope() as session:
            c = session.get(Campaign, campaign_id)
            if not c:
                QMessageBox.warning(self, "Campaign Not Found", "Selected campaign could not be found.")
                return
            self._campaign_id = c.id
            self._campaign_name = c.name
            self._wa_body_tpl = c.wa_body or ""
            att_ids = c.attachment_ids
            self._attachment_paths = []
            if att_ids:
                for att in session.query(Attachment).filter(Attachment.id.in_(att_ids)).all():
                    if Path(att.stored_path).exists():
                        self._attachment_paths.append(att.stored_path)
            pending = (
                session.query(CampaignRecipient)
                .filter(CampaignRecipient.campaign_id == campaign_id, CampaignRecipient.wa_status == "pending")
                .order_by(CampaignRecipient.id.asc())
                .all()
            )
            self._queue = [
                {
                    "id": r.id,
                    "name": r.contact_name,
                    "phone": r.contact_phone,
                    "merge_data": r.merge_data,
                }
                for r in pending
            ]

        has_files = bool(self._attachment_paths)
        self.btn_copy_files.setVisible(has_files)
        self.btn_open_files.setVisible(has_files)
        if has_files:
            self.btn_copy_files.setText(f" Copy {len(self._attachment_paths)} File(s) (Ctrl+V)")

        self.queue_card.setVisible(True)
        self._email_poll.start()
        self._update_email_badge()
        self._refresh_queue_ui()
        if not self._queue:
            show_toast(self, "No pending WhatsApp recipients left in this campaign.", "info")
        else:
            # Enter clean full-window focus mode automatically so WA Web preview is HUGE & clear!
            self.set_focus_mode(True)
            self._open_next_chat()

    def set_focus_mode(self, enabled: bool) -> None:
        self._focus_mode = enabled
        self.banner_risk.setVisible(not enabled)
        self._toolbar_wrap.setVisible(not enabled)
        self.btn_exit_fs.setVisible(enabled)
        self.btn_fullscreen.setText(" Exit Full Screen" if enabled else " Full Screen WA")
        self.focus_mode_changed.emit(enabled)

    def _copy_attachments_to_clipboard(self) -> None:
        valid_paths = [p for p in self._attachment_paths if Path(p).exists()]
        if not valid_paths:
            show_toast(self, "No attachment files found.", "warning")
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in valid_paths])
        QGuiApplication.clipboard().setMimeData(mime)
        paste_key = "Cmd+V" if sys.platform == "darwin" else "Ctrl+V"
        show_toast(self, f"Copied {len(valid_paths)} file(s)! Press {paste_key} inside the WhatsApp Web chat to attach.", "success")
        if self._web_view is not None:
            self._web_view.setFocus()

    def _open_attachments_folder(self) -> None:
        if not self._attachment_paths:
            return
        folder = Path(self._attachment_paths[0]).parent
        if folder.exists():
            open_path_in_file_manager(folder)

    def _update_email_badge(self) -> None:
        if self._campaign_id is None:
            self.lbl_email_progress.setVisible(False)
            return
        with session_scope() as session:
            c = session.get(Campaign, self._campaign_id)
            ch_mode = c.channel_mode if c else "whatsapp"
            em_rows = (
                session.query(CampaignRecipient.email_status)
                .filter(CampaignRecipient.campaign_id == self._campaign_id)
                .all()
            )
        if ch_mode == "whatsapp":
            self.lbl_email_progress.setVisible(False)
            return
        em_sent = sum(1 for (st,) in em_rows if st in ("sent", "delivered", "read"))
        em_pend = sum(1 for (st,) in em_rows if st in ("pending", "sending"))
        em_fail = sum(1 for (st,) in em_rows if st == "failed")
        self.lbl_email_progress.setVisible(True)
        if em_pend > 0:
            self.lbl_email_progress.set_variant("running", f"Email: {em_sent} sent · {em_pend} pending")
        elif em_fail > 0:
            self.lbl_email_progress.set_variant("warning", f"Email: {em_sent} sent · {em_fail} failed")
        else:
            self.lbl_email_progress.set_variant("completed", f"Email Done: {em_sent} sent")

    def _pick_delay_seconds(self) -> int:
        try:
            d_min = max(5, int(get_setting("wa_delay_min_sec", "60") or 60))
            d_max = max(d_min, int(get_setting("wa_delay_max_sec", "120") or 120))
        except ValueError:
            d_min, d_max = 60, 120
        return d_min if d_min == d_max else random.randint(d_min, d_max)

    def _refresh_queue_ui(self) -> None:
        remaining_count = len(self._queue) + (1 if self._current_item else 0)
        if self._current_item:
            self.lbl_queue_info.setText(
                f"<b>{self._campaign_name}</b>  ·  Ready in WA Web: <b>{self._current_item['name']}</b> ({self._current_item['phone']})  ·  "
                f"{remaining_count} remaining — press <b>Enter</b> in chat to send"
            )
            self.queue_card.setStyleSheet(
                f"#Card {{ background-color: {Colors.WHATSAPP_BG}; border: 1.5px solid {Colors.WHATSAPP}; border-radius: 8px; }}"
            )
        elif self._remaining_sec > 0:
            mm, ss = divmod(self._remaining_sec, 60)
            self.lbl_queue_info.setText(
                f"<b>{self._campaign_name}</b>  ·  Waiting random break before next chat  ·  {remaining_count} remaining"
            )
            self.badge_countdown.set_variant("paused" if self._timer_paused else "pending", f"Next in {mm:02d}:{ss:02d}")
            self.queue_card.setStyleSheet(
                f"#Card {{ background-color: {Colors.BG_SURFACE}; border: 1px solid {Colors.BORDER}; border-radius: 8px; }}"
            )
        else:
            self.lbl_queue_info.setText(
                f"<b>{self._campaign_name}</b>  ·  {remaining_count} pending WhatsApp recipient(s)."
            )
            self.badge_countdown.set_variant("whatsapp" if remaining_count else "completed", "Ready" if remaining_count else "Done")
            self.queue_card.setStyleSheet(
                f"#Card {{ background-color: {Colors.BG_SURFACE}; border: 1px solid {Colors.BORDER}; border-radius: 8px; }}"
            )

        self.btn_open_next.setEnabled(bool(self._queue) and self._current_item is None)
        self.btn_mark_sent.setEnabled(self._current_item is not None)
        self.btn_skip.setEnabled(self._current_item is not None)
        self.btn_pause_q.setEnabled(self._remaining_sec > 0)
        self.btn_pause_q.setText("Resume Timer" if self._timer_paused else "Pause Timer")

        active = bool(self._queue or self._current_item or self._remaining_sec > 0 or self.queue_card.isVisible())
        if not active:
            state = "idle"
        elif self._current_item is not None:
            state = "open"
        elif self._remaining_sec > 0:
            state = "waiting"
        elif self._queue:
            state = "ready"
        else:
            state = "idle"
        next_item = self._current_item or (self._queue[0] if self._queue else None)
        self.queue_state_changed.emit({
            "active": active and state != "idle",
            "state": state,
            "campaign_name": self._campaign_name,
            "name": next_item["name"] if next_item else "",
            "phone": next_item["phone"] if next_item else "",
            "remaining_sec": self._remaining_sec,
            "paused": self._timer_paused,
            "remaining_count": remaining_count,
        })

    def _open_next_chat(self) -> None:
        if not self._queue:
            self._current_item = None
            self._refresh_queue_ui()
            show_toast(self, "WhatsApp Web queue finished!", "success")
            return
        self._countdown.stop()
        self._remaining_sec = 0
        self._timer_paused = False

        item = self._queue.pop(0)
        text, unres = render_template(self._wa_body_tpl, item["merge_data"], is_html=False)
        if unres:
            with session_scope() as session:
                rec = session.get(CampaignRecipient, item["id"])
                if rec:
                    rec.wa_status = "skipped"
                    rec.wa_error = f"Unresolved placeholders: {', '.join(unres)}"
            self._open_next_chat()
            return

        self._current_item = item
        self._chat_loaded_ready = False
        self._advance_scheduled = False
        self.badge_countdown.set_variant("running", "Press Enter Only")
        self._refresh_queue_ui()
        self.open_chat_link(item["phone"], text)
        if self._web_view is not None:
            self._web_view.setFocus()

    def _mark_sent_and_wait(self) -> None:
        if not self._current_item:
            return
        item = self._current_item
        self._current_item = None
        self._chat_loaded_ready = False
        self._advance_scheduled = False
        with session_scope() as session:
            rec = session.get(CampaignRecipient, item["id"])
            if rec:
                rec.wa_status = "sent"
                rec.wa_message_id = "WA-WEB-MANUAL"
                rec.wa_sent_at = datetime.now(timezone.utc)
                rec.wa_attempts += 1
        log_activity(
            "WhatsApp Web chat marked sent by user.",
            level="success",
            category="delivery",
            channel="whatsapp",
            campaign_id=self._campaign_id,
            recipient_name=item["name"],
            recipient_target=item["phone"],
        )

        # Mark campaign completed if zero pending items left
        if self._campaign_id is not None:
            stats = get_campaign_stats(self._campaign_id)
            if stats["pending"] == 0:
                self._email_poll.stop()
                self._update_email_badge()
                with session_scope() as session:
                    c = session.get(Campaign, self._campaign_id)
                    if c:
                        c.status = "completed"
                        c.completed_at = datetime.now(timezone.utc)

        if self._queue:
            self._remaining_sec = self._pick_delay_seconds()
            self._timer_paused = False
            self._countdown.start()
            mm, ss = divmod(self._remaining_sec, 60)
            show_toast(self, f"Marked sent! Next chat opens in {mm:02d}:{ss:02d}.", "success")
        else:
            show_toast(self, "All queued WhatsApp Web chats completed!", "success")
        self._refresh_queue_ui()

    def _skip_current(self) -> None:
        if not self._current_item:
            return
        item = self._current_item
        self._current_item = None
        with session_scope() as session:
            rec = session.get(CampaignRecipient, item["id"])
            if rec:
                rec.wa_status = "skipped"
                rec.wa_error = "Skipped in WhatsApp Web queue"
        self._refresh_queue_ui()
        if self._queue:
            self._open_next_chat()

    def _toggle_pause_timer(self) -> None:
        if self._remaining_sec <= 0:
            return
        self._timer_paused = not self._timer_paused
        self._refresh_queue_ui()

    def _on_tick(self) -> None:
        if self._timer_paused or self._remaining_sec <= 0:
            return
        self._remaining_sec -= 1
        if self._remaining_sec <= 0:
            self._countdown.stop()
            # Pre-fill the next recipient's chat inside the open WhatsApp Web view,
            # highlight the bar green, and focus the chat box so the user presses real Enter to send!
            self._open_next_chat()
        else:
            self._refresh_queue_ui()

    def trigger_open_ready(self) -> bool:
        """Open the next ready recipient's chat (called when user clicks the green button or presses Enter)."""
        if self._queue and self._current_item is None and self._remaining_sec <= 0:
            self._open_next_chat()
            return True
        return False

    def stop_queue(self) -> None:
        self._countdown.stop()
        self._email_poll.stop()
        self._remaining_sec = 0
        self._timer_paused = False
        self._current_item = None
        self._queue.clear()
        self.queue_card.setVisible(False)
        self.set_focus_mode(False)
        self.queue_state_changed.emit({
            "active": False, "state": "idle", "campaign_name": "", "name": "", "phone": "",
            "remaining_sec": 0, "paused": False, "remaining_count": 0,
        })
        show_toast(self, "WhatsApp Web queue stopped.", "info")

    def _clear_session(self) -> None:
        if not confirm_action(
            self,
            "Logout WhatsApp Web Session",
            "Clear the saved WhatsApp Web session on this computer? You will need to scan the QR code again.",
        ):
            return
        try:
            if self._profile is not None:
                self._profile.cookieStore().deleteAllCookies()
                self._profile.clearHttpCache()
            if self._web_view is not None:
                self._web_view.load(QUrl(WHATSAPP_WEB_URL))
            else:
                shutil.rmtree(get_wa_web_profile_dir(), ignore_errors=True)
                get_wa_web_profile_dir()
            show_toast(self, "WhatsApp Web session cleared.", "info")
        except Exception as exc:
            QMessageBox.warning(self, "Logout Error", str(exc))
