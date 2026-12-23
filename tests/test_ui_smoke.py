"""Headless Qt UI smoke test for simplified Apaka Legal Bulk Messenger (6 tabs, 5-step wizard, no fake names)."""

from __future__ import annotations

from pathlib import Path


def test_all_pages_and_wizards_instantiate(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("COUNSELREACH_DATA_DIR", str(tmp_path / "ui_data"))

    from PySide6.QtWidgets import QApplication

    from counselreach import APP_NAME
    from counselreach.core.database import init_database, reset_engine
    from counselreach.ui.main_window import NAV_ITEMS, MainWindow
    from counselreach.ui.theme import apply_theme
    from counselreach.ui.wizards.campaign_wizard import CampaignWizard
    from counselreach.ui.wizards.import_wizard import ImportExcelWizard

    app = QApplication.instance() or QApplication([])
    apply_theme(app)

    reset_engine()
    init_database()
    try:
        win = MainWindow()
        assert APP_NAME == "Apaka Legal Bulk Messenger"
        assert APP_NAME in win.windowTitle()
        assert len(NAV_ITEMS) == 7
        win.resize(1320, 780)
        win.show()
        app.processEvents()

        for key, _label, _icon in NAV_ITEMS:
            win.navigate(key)
            app.processEvents()

        # Verify Compose & Preview shows clean empty state with NO hardcoded sample names
        win.navigate("studio")
        studio = win._pages["studio"]
        preview_text = studio.wa_preview.toPlainText()
        assert "Rahul" not in preview_text
        assert "Amit" not in preview_text
        assert "Priya" not in preview_text
        assert "Import an Excel file" in preview_text

        # Verify both wizards instantiate cleanly
        iw = ImportExcelWizard(win)
        assert iw.stack.count() == 3
        iw.close()

        cw = CampaignWizard(win)
        assert cw.stack.count() == 5
        cw.close()

        # Regression test: Step 3 dynamic chips with custom columns must never overlap/expand
        import json
        from PySide6.QtWidgets import QPushButton
        from counselreach.core.database import session_scope
        from counselreach.core.models import Contact, ContactList

        with session_scope() as session:
            cl = ContactList(
                name="Regression List",
                detected_columns_json=json.dumps(["Name", "Email", "number", "City"]),
            )
            session.add(cl)
            session.flush()
            session.add(
                Contact(
                    list_id=cl.id,
                    name="Test User",
                    email="test@example.com",
                    email_valid=True,
                    phone_raw="9876543210",
                    phone_e164="+919876543210",
                    phone_valid=True,
                    custom_fields_json=json.dumps({"Name": "Test User", "number": "9876543210"}),
                )
            )
            lid = cl.id

        cw2 = CampaignWizard(win, preselected_list_id=lid)
        cw2.show()
        cw2._on_list_changed()  # trigger rebuild multiple times
        cw2._on_list_changed()
        cw2._go_to_step(2)
        app.processEvents()
        chips = cw2.fields_container.findChildren(QPushButton)
        assert len(chips) >= 1
        assert all(c.height() <= 32 for c in chips)
        step3_direct_buttons = [
            b for b in cw2.stack.widget(2).findChildren(QPushButton)
            if b.property("variant") == "chip" and b.parent() is cw2.stack.widget(2)
        ]
        assert step3_direct_buttons == []
        cw2.close()

        # Verify persistent bottom WA Queue Bar state transitions (waiting -> ready -> open -> idle)
        win._on_wa_queue_state({
            "active": True, "state": "waiting", "name": "Test Contact", "phone": "+919876543210",
            "remaining_sec": 75, "paused": False, "remaining_count": 2,
        })
        assert not win.wa_bar.isHidden()
        assert "01:15" in win.lbl_wa_bar.text()
        assert not win.btn_wa_bar_action.isEnabled()

        win._on_wa_queue_state({
            "active": True, "state": "ready", "name": "Test Contact", "phone": "+919876543210",
            "remaining_sec": 0, "paused": False, "remaining_count": 2,
        })
        assert win.btn_wa_bar_action.isEnabled()
        assert "Press Enter" in win.lbl_wa_bar.text()

        win._on_wa_queue_state({
            "active": True, "state": "open", "name": "Test Contact", "phone": "+919876543210",
            "remaining_sec": 0, "paused": False, "remaining_count": 2,
        })
        assert "Mark Sent" in win.btn_wa_bar_action.text()

        win._on_wa_queue_state({"active": False, "state": "idle"})
        assert win.wa_bar.isHidden()

        # Verify read-only Enter eventFilter (Shift+Enter ignored, plain Enter schedules advance without blocking)
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent

        wa_w = win._pages["settings"].wa_web
        wa_w._current_item = {"id": 999, "name": "Test", "phone": "+919876543210", "merge_data": {}}
        wa_w._chat_loaded_ready = True
        wa_w._advance_scheduled = False

        # Shift+Enter should NOT schedule advance
        ev_shift = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        assert wa_w.eventFilter(wa_w, ev_shift) is False
        assert wa_w._advance_scheduled is False

        # Plain Enter should schedule advance and still return False (pass-through to WA Web!)
        ev_enter = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        assert wa_w.eventFilter(wa_w, ev_enter) is False
        assert wa_w._advance_scheduled is True

        # Reset cleanly so no stray timer fires
        wa_w._current_item = None
        wa_w._chat_loaded_ready = False
        wa_w._advance_scheduled = False

        # Verify WhatsApp Web URL normalization & StrictMode encoding
        assert wa_w.normalize_wa_digits("9876543210") == "919876543210"
        assert wa_w.normalize_wa_digits("09876543210") == "919876543210"
        assert wa_w.normalize_wa_digits("+91 98765-43210") == "919876543210"
        qurl = wa_w.build_wa_send_url("9876543210", "Hello World\nTest")
        encoded_url = bytes(qurl.toEncoded()).decode("ascii")
        assert qurl.isValid()
        assert "web.whatsapp.com/send/?phone=919876543210" in encoded_url
        assert "type=phone_number&app_absent=0" in encoded_url

        # Verify Delete All button exists and deletes all contacts when confirmed
        win.navigate("contacts")
        cp = win._pages["contacts"]
        assert cp.btn_delete_all.isEnabled() is True
        monkeypatch.setattr("counselreach.ui.pages.contacts_page.confirm_action", lambda *a, **kw: True)
        cp._delete_all()
        with session_scope() as session:
            assert session.query(Contact).count() == 0
            assert session.query(ContactList).count() == 0
        assert cp.btn_delete_all.isEnabled() is False

        win.close()
        app.processEvents()
    finally:
        reset_engine()
