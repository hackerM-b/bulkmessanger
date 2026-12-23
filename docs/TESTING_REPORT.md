# CounselReach v1.0.0 — Testing & Verification Report

**Date:** 2026-12-20  
**Environment:** Windows 10/11 x64 (`Windows-10-10.0.26300-SP0`), Python `3.10.0`, PySide6 `6.12.1`, SQLAlchemy `2.0.59`, Alembic `1.20.1`, PyInstaller `6.22.3`, Inno Setup `6.7.3`.

---

## 1. Automated Unit & Integration Tests (`pytest -v`)

All **17 / 17** tests passed cleanly in **3.96s** with zero warnings:

| Suite | Tests | Verified Scope |
|---|---|---|
| `tests/test_personalization.py` | 7 passed | `[Field]` & `{{Field}}` rendering, canonical alias resolution (`Advocate Name` → `Name`, `Years of Experience` → `Experience`, `Mobile Number` → `Phone`), HTML escaping, strict unresolved-token blocking, unknown/missing field validation, placeholder extraction, HTML → plain text conversion |
| `tests/test_excel_importer.py` | 3 passed | Email validation (`email-validator`), international phone validation & E.164 normalization (`phonenumbers`), multi-sheet XLSX reading, auto header detection, fuzzy column mapping (keeping custom columns like `College` verbatim), duplicate detection, invalid/missing counts, CSV import, transactional DB commit |
| `tests/test_document_and_attachments.py` | 3 passed | TXT & DOCX message import (preserving headings, bold, bullet lists), attachment format & size limit validation, explicit rejection of `.exe` and empty files, SHA-256 deduplication, DB storage & deletion |
| `tests/test_campaign_engine.py` | 1 passed | End-to-end multi-channel campaign execution (Dry-Run mocks), dynamic personalization per recipient, suppression/opt-out enforcement, unresolved placeholder skipping, simulated transient failure + retry recovery, restart recovery (`running`/`sending` → `paused`/`pending`), XLSX & CSV report exports |
| `tests/test_security_and_db.py` | 2 passed | Alembic `0001` migration check, SQLite hot backup & validated restore with pre-restore safety snapshot, secret masking |
| `tests/test_ui_smoke.py` | 1 passed | Offscreen instantiation of `MainWindow`, all 11 navigation pages, 3-step `ImportExcelWizard`, 10-step `CampaignWizard`, and live Message Studio personalization preview |

---

## 2. Visual QA & UI Alignment Review

Real-font Windows renders (`WA_DontShowOnScreen`) were generated and visually inspected across:
- **Overview**, **Contacts**, **Contact Lists**, **Campaigns & Live Monitor**, **Message Studio**, **Integrations**, **Import Excel Wizard**, and **Campaign Creation Wizard**.

Issues discovered and fixed during visual QA:
1. **SVG icon clipping**: Passed explicit `QRectF(0, 0, size, size)` to `QSvgRenderer.render()` for HiDPI 2× pixmaps across all Lucide icons and the brand monogram.
2. **Table badge & action clipping**: Widened `Mode`, `Status`, `Level`, `WhatsApp Status`, and Contact Lists `Actions` columns; increased Contact Lists row height to 52px with compact cell button padding.
3. **Disabled button states**: Added `:disabled` QSS rules for `success`, `danger`, and `danger-soft` button variants.
4. **Contacts & Message Studio toolbar density**: Split Contacts into a clean 2-row header/filter bar and tightened Message Studio source controls for comfortable layout at 1366px and below.
5. **Wizard polish**: Used Qt 6 `form.setRowVisible()` in `ImportExcelWizard` to collapse hidden rows, and scoped `#WizardRail` border selector in `CampaignWizard` so child labels have no stray borders.

---

## 3. Standalone Windows EXE & Installer Verification

| Artifact | Path | Size | Status |
|---|---|---|---|
| Standalone executable folder | `dist\CounselReach\CounselReach.exe` | 15.8 MB EXE (266.8 MB full bundle) | Built & verified |
| Windows installer | `dist\CounselReach-Setup.exe` | 58.55 MB (LZMA2) | Built & verified |

End-to-end packaging test executed:
1. Silently installed `CounselReach-Setup.exe` into an isolated temp directory (`ExitCode = 0`).
2. Verified `CounselReach.exe` and `samples\sample_contacts.xlsx` were deployed cleanly.
3. Stripped Python from `PATH` (`C:\Windows\System32;C:\Windows;C:\Windows\System32\Wbem`) and pointed `COUNSELREACH_DATA_DIR` to a fresh directory outside the install location.
4. Launched the installed `CounselReach.exe` and verified:
   - Process remained alive cleanly after startup (`True`).
   - Rotating log file created at `<data_dir>\logs\counselreach.log` with zero errors.
   - SQLite database created outside the installation directory at `<data_dir>\data\counselreach.db`.
   - Alembic migration `0001` applied cleanly (`alembic_version = [('0001',)]`).
   - All **12** tables and **17** default settings initialized.
5. Uninstalled cleanly via `unins000.exe /VERYSILENT`.

---

## 4. Items Requiring External Environment / Live Accounts

To maintain honest QA reporting (no simulated data claimed as real delivery):
- **Live API Delivery**: Meta WhatsApp Business Cloud API, Gmail API (OAuth 2.0), and Microsoft Graph API are implemented against their official endpoints, but live delivery testing requires your own authorized Meta WABA / Google Cloud OAuth / Azure App credentials. Use **Dry-Run Mode** for local testing until credentials are configured under **Integrations**.
- **Clean Separate Windows VM Test**: The installed EXE was verified with Python stripped from `PATH` on this development host; testing `CounselReach-Setup.exe` inside a completely separate clean Windows 10/11 VM (without VC++/Python installed) is recommended prior to commercial distribution.
