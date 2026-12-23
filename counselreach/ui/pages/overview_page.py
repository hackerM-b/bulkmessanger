"""Overview Dashboard — Executive summary, channel metrics, and quick actions."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from counselreach.core.database import session_scope
from counselreach.core.models import ActivityLog, Campaign
from counselreach.core.reporting import get_overview_metrics
from counselreach.ui.theme import Colors
from counselreach.ui.widgets import (
    BarChartWidget,
    Card,
    SectionHeader,
    StatCard,
    configure_table,
    make_badge_cell,
    make_button,
)


class OverviewPage(QWidget):
    """Executive overview dashboard with real live database metrics."""

    def __init__(
        self,
        *,
        on_navigate: Callable[[str], None],
        on_import_excel: Callable[[], None],
        on_new_campaign: Callable[[], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._on_navigate = on_navigate
        self._on_import_excel = on_import_excel
        self._on_new_campaign = on_new_campaign
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 22, 24, 24)
        lay.setSpacing(18)

        # Quick Actions Bar
        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)
        lbl_intro = QLabel("Import Excel contacts, connect your WhatsApp & Email accounts, and send real personalized campaigns.")
        lbl_intro.setStyleSheet(f"color: {Colors.TEXT_SECONDARY}; font-size: 13px;")
        lbl_intro.setWordWrap(True)
        actions_row.addWidget(lbl_intro, 1)
        actions_row.addWidget(make_button("Connect Accounts", icon_name="settings", on_click=lambda: self._on_navigate("settings")))
        actions_row.addWidget(make_button("Import Excel", icon_name="upload", on_click=self._on_import_excel))
        actions_row.addWidget(make_button("New Campaign", variant="primary", icon_name="plus", on_click=self._on_new_campaign))
        lay.addLayout(actions_row)

        # KPI Grid (2 rows x 4 columns = clean balanced grid)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.stat_contacts = StatCard("Total Contacts", "0", "Across all lists", "contacts", Colors.PRIMARY)
        self.stat_lists = StatCard("Contact Lists", "0", "Excel / CSV sources", "lists", Colors.TEXT_SECONDARY)
        self.stat_email_sent = StatCard("Emails Sent", "0", "Cumulative", "mail", Colors.INFO)
        self.stat_wa_sent = StatCard("WhatsApp Sent", "0", "Cumulative", "message", Colors.WHATSAPP)
        self.stat_delivered = StatCard("Delivered", "0", "Provider confirmed", "check-circle", Colors.SUCCESS)
        self.stat_pending = StatCard("Pending Queue", "0", "Awaiting dispatch", "campaigns", Colors.WARNING)
        self.stat_failed = StatCard("Failed", "0", "Retry eligible", "alert", Colors.DANGER)
        self.stat_suppressed = StatCard("Suppressed / Opt-Out", "0", "Compliance protected", "shield", Colors.TEXT_MUTED)

        cards = [
            self.stat_contacts,
            self.stat_lists,
            self.stat_email_sent,
            self.stat_wa_sent,
            self.stat_delivered,
            self.stat_pending,
            self.stat_failed,
            self.stat_suppressed,
        ]
        for idx, c in enumerate(cards):
            grid.addWidget(c, idx // 4, idx % 4)
        lay.addLayout(grid)

        # Middle split: Delivery Breakdown Chart + Active Campaigns
        mid = QHBoxLayout()
        mid.setSpacing(14)

        chart_card = Card()
        chart_card.body_layout.addWidget(
            SectionHeader("Channel Delivery Breakdown", "Aggregate recipient outcomes across campaigns")
        )
        self.chart = BarChartWidget()
        chart_card.body_layout.addWidget(self.chart)
        mid.addWidget(chart_card, 1)

        camp_card = Card()
        camp_card.body_layout.addWidget(
            SectionHeader(
                "Recent Campaigns",
                "Latest outreach runs and current status",
                right_widget=make_button("View All", variant="ghost", on_click=lambda: self._on_navigate("campaigns")),
            )
        )
        self.tbl_campaigns = QTableWidget(0, 3)
        self.tbl_campaigns.setHorizontalHeaderLabels(["Campaign", "Channels", "Status"])
        configure_table(self.tbl_campaigns, stretch_last=True)
        self.tbl_campaigns.setColumnWidth(0, 230)
        self.tbl_campaigns.setColumnWidth(1, 100)
        self.tbl_campaigns.setMinimumHeight(190)
        camp_card.body_layout.addWidget(self.tbl_campaigns)
        mid.addWidget(camp_card, 1)

        lay.addLayout(mid)

        # Recent Activity Logs
        act_card = Card()
        act_card.body_layout.addWidget(
            SectionHeader(
                "Recent Activity",
                "Live audit trail of imports, deliveries, and system events",
                right_widget=make_button("Open Logs", variant="ghost", on_click=lambda: self._on_navigate("logs")),
            )
        )
        self.tbl_activity = QTableWidget(0, 4)
        self.tbl_activity.setHorizontalHeaderLabels(["Time", "Level", "Category", "Event"])
        configure_table(self.tbl_activity, stretch_last=True)
        self.tbl_activity.setColumnWidth(0, 150)
        self.tbl_activity.setColumnWidth(1, 108)
        self.tbl_activity.setColumnWidth(2, 110)
        self.tbl_activity.setMinimumHeight(210)
        act_card.body_layout.addWidget(self.tbl_activity)
        lay.addWidget(act_card)

        lay.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

    def refresh(self) -> None:
        m = get_overview_metrics()
        self.stat_contacts.set_value(f"{m['total_contacts']:,}")
        self.stat_lists.set_value(f"{m['total_lists']:,}")
        self.stat_email_sent.set_value(f"{m['email_sent']:,}")
        self.stat_wa_sent.set_value(f"{m['wa_sent']:,}")
        self.stat_delivered.set_value(f"{m['delivered']:,}")
        self.stat_pending.set_value(f"{m['pending']:,}")
        self.stat_failed.set_value(f"{m['failed']:,}")
        self.stat_suppressed.set_value(f"{m['suppressed']:,}")

        self.chart.set_data(
            [
                ("Email Sent", m["email_sent"], Colors.PRIMARY),
                ("WhatsApp Sent", m["wa_sent"], Colors.WHATSAPP),
                ("Delivered", m["delivered"], Colors.SUCCESS),
                ("Read", m["read"], "#0284C7"),
                ("Pending", m["pending"], Colors.WARNING),
                ("Skipped", m["skipped"], Colors.TEXT_FAINT),
                ("Suppressed", m["suppressed"], "#7C3AED"),
                ("Failed", m["failed"], Colors.DANGER),
            ]
        )

        with session_scope() as session:
            camps = session.query(Campaign).order_by(Campaign.created_at.desc()).limit(6).all()
            self.tbl_campaigns.setRowCount(len(camps))
            for r, c in enumerate(camps):
                self.tbl_campaigns.setItem(r, 0, QTableWidgetItem(c.name))
                self.tbl_campaigns.setItem(r, 1, QTableWidgetItem(c.channel_mode.upper()))
                self.tbl_campaigns.setCellWidget(r, 2, make_badge_cell(c.status.title(), c.status))

            logs = session.query(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(8).all()
            self.tbl_activity.setRowCount(len(logs))
            for r, log in enumerate(logs):
                ts = log.created_at.strftime("%Y-%m-%d %H:%M:%S") if log.created_at else ""
                self.tbl_activity.setItem(r, 0, QTableWidgetItem(ts))
                lvl_var = "success" if log.level == "success" else "warning" if log.level == "warning" else "error" if log.level == "error" else "neutral"
                self.tbl_activity.setCellWidget(r, 1, make_badge_cell(log.level.upper(), lvl_var))
                self.tbl_activity.setItem(r, 2, QTableWidgetItem(log.category.title()))
                msg_item = QTableWidgetItem(log.message)
                msg_item.setToolTip(log.message)
                self.tbl_activity.setItem(r, 3, msg_item)
