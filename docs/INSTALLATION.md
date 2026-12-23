# CounselReach — Installation Guide

## For End Users (No Python / Node.js Required)

### Option A: Windows Installer (`CounselReach-Setup.exe`)
1. Double-click **`CounselReach-Setup.exe`**.
2. Follow the setup wizard prompts (installs cleanly without administrator privileges if desired).
3. Optionally check **Create a desktop shortcut**.
4. Launch **CounselReach** from the Start Menu or Desktop icon.

No Python, Node.js, React, npm, terminal commands, or developer tools are required on the target Windows 10/11 machine.

### Option B: Standalone Portable Folder (`dist\CounselReach\`)
1. Extract the entire `CounselReach` folder to a location such as `C:\Apps\CounselReach\`.
2. Double-click **`CounselReach.exe`**.
3. Keep all files in the folder together (`_internal` contains the bundled Qt 6 plugins and Python runtime).

### Data & Storage Location
CounselReach never stores your database or uploaded files inside the installation directory. All user data lives safely in:

```
%LOCALAPPDATA%\CounselReach\
├── data\counselreach.db      # SQLite database (WAL mode, Alembic migrations)
├── attachments\              # Uploaded PDF / DOCX / TXT / image attachments
├── backups\                  # Consistent database backup snapshots
├── auth\                     # DPAPI-encrypted token fallback (primary is Windows Credential Manager)
└── logs\counselreach.log     # Rotating application logs
```

Because application data is separate from the program directory, upgrading or reinstalling CounselReach preserves all contacts, templates, campaigns, and logs.

---

## For Developers (Building From Source)

```powershell
# 1. Create virtual environment (Python 3.10–3.12 recommended)
python -m venv .venv
.\.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Generate icon & sample Excel file
python scripts\generate_assets.py

# 4. Run automated tests
pytest -v

# 5. Run application in development mode
python run_dev.py

# 6. Build standalone Windows EXE (and Inno Setup installer if ISCC is installed)
python scripts\build_exe.py
```
