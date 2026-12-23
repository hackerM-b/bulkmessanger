# CounselReach

**Enterprise WhatsApp & Email Outreach Desktop Software for Windows**

CounselReach is a standalone commercial-grade Windows desktop application built with **Python**, **PySide6**, **SQLAlchemy**, **SQLite**, and **Alembic**. It enables businesses to import contacts from Excel/CSV with intelligent column mapping, compose dynamically personalized messages, manage attachments, enforce per-channel consent & suppression lists, and send authorized outreach via official **Meta WhatsApp Business Cloud API**, **Gmail API (OAuth 2.0)**, and **Microsoft Graph API**.

## Documentation
- [Installation Guide](docs/INSTALLATION.md)
- [API & Security Configuration](docs/CONFIGURATION.md)
- [Quick User Guide](docs/USER_GUIDE.md)
- [Testing Report](docs/TESTING_REPORT.md)

## Key Modules
1. **Overview** — Executive KPI cards, channel delivery breakdown chart, recent campaigns & audit trail
2. **Contacts** — Search, filter, sort, paginate, bulk edit/opt-out/delete, separate Email & WhatsApp consent, suppression list, import history, XLSX/CSV export
3. **Contact Lists** — Multi-sheet Excel/CSV import wizard with auto header recognition, fuzzy mapping, validation & duplicate detection
4. **Campaigns & Live Monitor** — 10-step guided campaign wizard, live per-recipient status monitor, deterministic queue engine with Start/Pause/Resume/Stop/Retry Failed, restart recovery
5. **Message Studio** — Dual WhatsApp & Email composers, rich-text HTML toolbar, TXT/DOCX/PDF import, clickable dynamic Excel fields, instant recipient preview, placeholder validation
6. **Templates** — Saved WhatsApp & Email templates CRUD, duplication, Meta approved template metadata
7. **Attachments** — Drag-and-drop manager (PDF, DOCX, DOC, TXT, JPG, JPEG, PNG) with SHA-256 deduplication and provider size validation
8. **Activity Logs** — Searchable, filterable audit logs with JSON details inspector & export
9. **Reports** — Delivery funnel analytics and per-campaign XLSX/CSV report exports
10. **Integrations** — Official Meta WhatsApp Cloud API, Gmail API (OAuth 2.0), Microsoft Graph (MSAL OAuth 2.0), secure Windows Credential Manager storage, explicit Dry-Run mode
11. **Settings** — Organization profile, deterministic rate-limit defaults, Windows user-data paths, hot SQLite backup & restore with safety snapshots
