"""Campaigns Page & Live Campaign Monitor Dashboard."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.campaign_engine import (
    CampaignRunner,
    get_campaign_stats,
    retry_failed_recipients,
)
from counselreach.core.database import session_scope
from counselreach.core.models import Campaign, CampaignRecipient
from counselreach.core.reporting import export_campaign_report
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    Card,
    EmptyState,
    SectionHeader,
    StatCard,
    StatusBadge,
    configure_table,
    confirm_action,
    make_badge_cell,
    make_button,
    show_toast,
)


class CampaignsPage(QWidget):
    """Unified Campaigns list and real-time Live Campaign Monitor."""

    def __init__(
        self,
        *,
        runner: CampaignRunner,
        on_new_campaign: Callable[[], None],
        on_open_wa_queue: Optional[Callable[[int], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.runner = runner
        self._on_new_campaign = on_new_campaign
        self._on_open_wa_queue = on_open_wa_queue
        self._selected_campaign_id: Optional[int] = None
        self._build_ui()

        # Live refresh timer when monitoring an active campaign
        self._timer = QTimer(self)
        self._timer.setInterval(1200)
        self._timer.timeout.connect(self._poll_live)

    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(
            SectionHeader("Campaigns & Live Monitor", "Create guided multi-channel campaigns and control live queue execution."),
            1,
        )
        top.addWidget(make_button("Refresh", icon_name="refresh", on_click=self.refresh))
        top.addWidget(make_button("New Campaign", variant="primary", icon_name="plus", on_click=self._on_new_campaign))
        lay.addLayout(top)

        self.splitter = QSplitter(Qt.Orientation.Vertical)

        # Top: Campaign list table
        list_card = Card(padding=12, spacing=8)
        self.tbl_campaigns = QTableWidget(0, 5)
        self.tbl_campaigns.setHorizontalHeaderLabels(["Campaign Name", "Channels", "Status", "Order", "Created"])
        configure_table(self.tbl_campaigns, stretch_last=True)
        self.tbl_campaigns.setColumnWidth(0, 260)
        self.tbl_campaigns.setColumnWidth(1, 105)
        self.tbl_campaigns.setColumnWidth(2, 125)
        self.tbl_campaigns.setColumnWidth(3, 130)
        self.tbl_campaigns.setMinimumHeight(150)
        self.tbl_campaigns.itemSelectionChanged.connect(self._on_campaign_selected)
        list_card.body_layout.addWidget(self.tbl_campaigns)
        self.splitter.addWidget(list_card)

        # Bottom: Live Monitor
        self.monitor_card = Card(padding=16, spacing=12)

        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.lbl_mon_title = QLabel("Select a campaign to monitor")
        self.lbl_mon_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.lbl_mon_meta = QLabel("")
        self.lbl_mon_meta.setStyleSheet(f"font-size: 12px; color: {Colors.TEXT_MUTED};")
        title_col.addWidget(self.lbl_mon_title)
        title_col.addWidget(self.lbl_mon_meta)
        hdr.addLayout(title_col, 1)

        self.badge_mon_status = StatusBadge("—", "neutral")
        hdr.addWidget(self.badge_mon_status)
        self.monitor_card.body_layout.addLayout(hdr)

        # Controls Bar
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.btn_start = make_button("Start", variant="primary", icon_name="play", on_click=self._start)
        self.btn_pause = make_button("Pause", icon_name="pause", on_click=self._pause)
        self.btn_resume = make_button("Resume", variant="success", icon_name="play", on_click=self._resume)
        self.btn_stop = make_button("Stop", variant="danger-soft", icon_name="stop", on_click=self._stop)
        self.btn_retry = make_button("Retry Failed", icon_name="refresh", on_click=self._retry_failed)
        self.btn_wa_queue = make_button("WA Web Queue", variant="success", icon_name="message", on_click=self._open_wa_queue)
        self.btn_export = make_button("Export Report", icon_name="download", on_click=self._export_report)
        self.btn_delete = make_button("Delete", variant="danger-soft", icon_name="trash", on_click=self._delete_campaign)
        for b in (self.btn_start, self.btn_pause, self.btn_resume, self.btn_stop, self.btn_retry, self.btn_wa_queue, self.btn_export):
            ctrl.addWidget(b)
        ctrl.addStretch()
        ctrl.addWidget(self.btn_delete)
        self.monitor_card.body_layout.addLayout(ctrl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.monitor_card.body_layout.addWidget(self.progress_bar)

        # 10 live metrics (2x5 grid)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.st_total = StatCard("Total Contacts", "0")
        self.st_eligible = StatCard("Total Eligible", "0")
        self.st_email_sent = StatCard("Email Sent", "0")
        self.st_wa_sent = StatCard("WhatsApp Sent", "0")
        self.st_delivered = StatCard("Delivered", "0")
        self.st_read = StatCard("Read", "0")
        self.st_failed = StatCard("Failed", "0")
        self.st_pending = StatCard("Pending", "0")
        self.st_skipped = StatCard("Skipped", "0")
        self.st_suppressed = StatCard("Suppressed", "0")
        stats = [
            self.st_total, self.st_eligible, self.st_email_sent, self.st_wa_sent, self.st_delivered,
            self.st_read, self.st_failed, self.st_pending, self.st_skipped, self.st_suppressed,
        ]
        for idx, s in enumerate(stats):
            grid.addWidget(s, idx // 5, idx % 5)
        self.monitor_card.body_layout.addLayout(grid)

        # Live recipient activity table
        self.tbl_recipients = QTableWidget(0, 7)
        self.tbl_recipients.setHorizontalHeaderLabels(
            ["Recipient", "Email", "Phone", "Email Status", "WhatsApp Status", "Message ID", "Details / Error"]
        )
        configure_table(self.tbl_recipients, stretch_last=True)
        self.tbl_recipients.setColumnWidth(0, 150)
        self.tbl_recipients.setColumnWidth(1, 180)
        self.tbl_recipients.setColumnWidth(2, 125)
        self.tbl_recipients.setColumnWidth(3, 120)
        self.tbl_recipients.setColumnWidth(4, 145)
        self.tbl_recipients.setColumnWidth(5, 165)
        self.tbl_recipients.setMinimumHeight(200)
        self.monitor_card.body_layout.addWidget(self.tbl_recipients, 1)

        self.splitter.addWidget(self.monitor_card)
        self.splitter.setSizes([210, 480])
        lay.addWidget(self.splitter, 1)

        self.empty = EmptyState(
            "campaigns",
            "No Campaigns Created Yet",
            "Use the 10-step Campaign Wizard to launch a personalized, authorized Email & WhatsApp campaign.",
            action_text="Create First Campaign",
            on_action=self._on_new_campaign,
        )
        self.empty.setVisible(False)
        lay.addWidget(self.empty, 1)

    def select_campaign(self, campaign_id: int) -> None:
        self._selected_campaign_id = campaign_id
        self.refresh()

    def refresh(self) -> None:
        with session_scope() as session:
            camps = session.query(Campaign).order_by(Campaign.created_at.desc()).all()
            camp_rows = [
                (c.id, c.name, c.channel_mode, c.execution_mode, c.status, c.channel_order, c.created_at)
                for c in camps
            ]

        has_camps = bool(camp_rows)
        self.splitter.setVisible(has_camps)
        self.empty.setVisible(not has_camps)
        if not has_camps:
            self._selected_campaign_id = None
            self._timer.stop()
            return

        self.tbl_campaigns.blockSignals(True)
        self.tbl_campaigns.setRowCount(len(camp_rows))
        selected_row = 0
        for r, (cid, name, ch_mode, _exec_mode, status, order, created) in enumerate(camp_rows):
            item = QTableWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, cid)
            self.tbl_campaigns.setItem(r, 0, item)
            self.tbl_campaigns.setItem(r, 1, QTableWidgetItem(ch_mode.upper()))
            self.tbl_campaigns.setCellWidget(r, 2, make_badge_cell(status.title(), status))
            self.tbl_campaigns.setItem(r, 3, QTableWidgetItem(order.replace("_", " ").title()))
            self.tbl_campaigns.setItem(r, 4, QTableWidgetItem(created.strftime("%Y-%m-%d %H:%M") if created else ""))
            if cid == self._selected_campaign_id:
                selected_row = r

        if self._selected_campaign_id is None and camp_rows:
            self._selected_campaign_id = camp_rows[0][0]
            selected_row = 0
        self.tbl_campaigns.selectRow(selected_row)
        self.tbl_campaigns.blockSignals(False)
        self._refresh_monitor()

    def _on_campaign_selected(self) -> None:
        sel = self.tbl_campaigns.selectedItems()
        if not sel:
            return
        item = self.tbl_campaigns.item(sel[0].row(), 0)
        if item:
            self._selected_campaign_id = int(item.data(Qt.ItemDataRole.UserRole))
            self._refresh_monitor()

    def _poll_live(self) -> None:
        if self._selected_campaign_id is not None:
            self._refresh_monitor()
            if not self.runner.is_running(self._selected_campaign_id):
                self._timer.stop()
                self.refresh()

    def _refresh_monitor(self) -> None:
        cid = self._selected_campaign_id
        if cid is None:
            return
        with session_scope() as session:
            c = session.get(Campaign, cid)
            if not c:
                return
            name, status, exec_mode, ch_mode, order = c.name, c.status, c.execution_mode, c.channel_mode, c.channel_order
            recs = (
                session.query(CampaignRecipient)
                .filter(CampaignRecipient.campaign_id == cid)
                .order_by(CampaignRecipient.id.asc())
                .limit(500)
                .all()
            )
            rec_data = [
                (
                    r.contact_name,
                    r.contact_email,
                    r.contact_phone,
                    r.email_status,
                    r.wa_status,
                    r.email_message_id or r.wa_message_id,
                    " | ".join(x for x in (r.email_error, r.wa_error) if x),
                )
                for r in recs
            ]

        self.lbl_mon_title.setText(name)
        self.lbl_mon_meta.setText(f"Campaign #{cid}  ·  Channels: {ch_mode.upper()}  ·  Order: {order.replace('_', ' ').title()}")
        self.badge_mon_status.set_variant(status, status.upper())

        stats = get_campaign_stats(cid)
        self.st_total.set_value(f"{stats['total_contacts']:,}")
        self.st_eligible.set_value(f"{stats['total_eligible']:,}")
        self.st_email_sent.set_value(f"{stats['email_sent']:,}")
        self.st_wa_sent.set_value(f"{stats['wa_sent']:,}")
        self.st_delivered.set_value(f"{stats['delivered']:,}")
        self.st_read.set_value(f"{stats['read']:,}")
        self.st_failed.set_value(f"{stats['failed']:,}")
        self.st_pending.set_value(f"{stats['pending']:,}")
        self.st_skipped.set_value(f"{stats['skipped']:,}")
        self.st_suppressed.set_value(f"{stats['suppressed']:,}")

        total_tasks = max(1, stats["email_sent"] + stats["wa_sent"] + stats["failed"] + stats["pending"])
        done_tasks = stats["email_sent"] + stats["wa_sent"] + stats["failed"]
        pct = 100 if (stats["pending"] == 0 and done_tasks > 0) else int((done_tasks / total_tasks) * 100)
        self.progress_bar.setValue(pct)

        # Control enablement
        is_running = self.runner.is_running(cid) or status == "running"
        self.btn_start.setEnabled(status in ("draft", "scheduled", "stopped") and stats["pending"] > 0)
        self.btn_pause.setEnabled(is_running and status == "running")
        self.btn_resume.setEnabled(status == "paused")
        self.btn_stop.setEnabled(is_running or status == "paused")
        self.btn_retry.setEnabled(stats["failed"] > 0)
        self.btn_wa_queue.setEnabled(ch_mode in ("whatsapp", "both") and stats["pending"] > 0)

        if is_running and not self._timer.isActive():
            self._timer.start()

        self.tbl_recipients.setRowCount(len(rec_data))
        for r, (rname, remail, rphone, est, wst, mid, err) in enumerate(rec_data):
            self.tbl_recipients.setItem(r, 0, QTableWidgetItem(rname))
            self.tbl_recipients.setItem(r, 1, QTableWidgetItem(remail or "—"))
            self.tbl_recipients.setItem(r, 2, QTableWidgetItem(rphone or "—"))
            self.tbl_recipients.setCellWidget(r, 3, make_badge_cell(est.replace("_", " ").title(), est))
            self.tbl_recipients.setCellWidget(r, 4, make_badge_cell(wst.replace("_", " ").title(), wst))
            mid_item = QTableWidgetItem(mid or "—")
            mid_item.setToolTip(mid)
            self.tbl_recipients.setItem(r, 5, mid_item)
            err_item = QTableWidgetItem(err or "—")
            err_item.setToolTip(err)
            self.tbl_recipients.setItem(r, 6, err_item)

    def _start(self) -> None:
        if self._selected_campaign_id is not None:
            self.runner.start(self._selected_campaign_id)
            self._timer.start()
            show_toast(self, "Campaign started.", "success")
            self.refresh()

    def _pause(self) -> None:
        if self._selected_campaign_id is not None:
            self.runner.pause(self._selected_campaign_id)
            show_toast(self, "Campaign paused.", "warning")
            self.refresh()

    def _resume(self) -> None:
        if self._selected_campaign_id is not None:
            self.runner.resume(self._selected_campaign_id)
            self._timer.start()
            show_toast(self, "Campaign resumed.", "success")
            self.refresh()

    def _stop(self) -> None:
        if self._selected_campaign_id is not None:
            if not confirm_action(self, "Stop Campaign", "Stop this campaign? Remaining pending recipients will stay queued and can be resumed later."):
                return
            self.runner.stop(self._selected_campaign_id)
            self._timer.stop()
            show_toast(self, "Campaign stopped.", "warning")
            self.refresh()

    def _retry_failed(self) -> None:
        if self._selected_campaign_id is not None:
            count = retry_failed_recipients(self._selected_campaign_id)
            if count > 0:
                self.runner.resume(self._selected_campaign_id)
                self._timer.start()
                show_toast(self, f"Retrying {count} failed item(s).", "info")
                self.refresh()

    def _open_wa_queue(self) -> None:
        if self._selected_campaign_id is not None and self._on_open_wa_queue:
            self._on_open_wa_queue(self._selected_campaign_id)

    def _export_report(self) -> None:
        if self._selected_campaign_id is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Campaign Report",
            f"campaign_{self._selected_campaign_id}_report.xlsx",
            "Excel Workbook (*.xlsx);;CSV File (*.csv)",
        )
        if not path_str:
            return
        try:
            out = export_campaign_report(self._selected_campaign_id, path_str)
            show_toast(self, f"Report saved to {out.name}", "success")
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _delete_campaign(self) -> None:
        cid = self._selected_campaign_id
        if cid is None:
            return
        if self.runner.is_running(cid):
            QMessageBox.warning(self, "Campaign Running", "Please stop the campaign before deleting it.")
            return
        if not confirm_action(self, "Delete Campaign", "Permanently delete this campaign and its recipient delivery records?"):
            return
        with session_scope() as session:
            c = session.get(Campaign, cid)
            if c:
                session.delete(c)
        self._selected_campaign_id = None
        show_toast(self, "Campaign deleted.", "info")
        self.refresh()
