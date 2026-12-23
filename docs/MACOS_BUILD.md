# Apaka Legal Bulk Messenger — macOS (.dmg) Build Guide (via GitHub Actions)

Aap bina Mac kharide **GitHub ke free macOS runner** se real **`ApakaLegalBulkMessenger-macOS-arm64.dmg`** (M1/M2/M3/M4 Macs ke liye) bana sakte hain!

## Step 1: Project ko GitHub par Push karein
PowerShell me `d:\bulkmessage sender` folder ke andar:

```powershell
git init
git add .
git commit -m "Add Apaka Legal Bulk Messenger with macOS GitHub Actions build"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_REPO>.git
git push -u origin main
```

*(Note: `.gitignore` pehle se `.venv/`, `dist/`, aur `build/` ko skip kar dega, isliye upload sirf ~1–2 MB ka hoga!)*

## Step 2: `.dmg` Download karein
1. GitHub par apna repo kholein → **`Actions`** tab par click karein.
2. Push karte hi **`Build macOS DMG (Apaka Legal Bulk Messenger)`** workflow automatically chal jayega (ya manual **`Run workflow`** button click karein — agar client ka purana **Intel Mac** hai to **`build_intel = true`** select karein!).
3. ~8–12 minutes me green checkmark ✅ aa jayega.
4. Workflow run par click karein → neeche **`Artifacts`** section se **`ApakaLegalBulkMessenger-macOS-arm64`** zip download karein → extract karein → andar **`ApakaLegalBulkMessenger-macOS-arm64.dmg`** milega!

## Step 3: Client ke Mac par Install kaise karein
1. `.dmg` file double-click karein aur **Apaka Legal Bulk Messenger** ko **`Applications`** folder me drag karein.
2. **Pehli baar open karte waqt** (kyunki app unsigned hai — bina $99/yr Apple Developer account ke):
   - **`Applications`** folder me app icon par **Right-click (Control+click) → Open → Open** karein!
   - *(Ya `System Settings → Privacy & Security → Open Anyway` click karein.)*
3. Uske baad app normally double-click se open hogi — client ko Python install karne ki zaroorat nahi hai!

## Data Location on macOS
```
~/Library/Application Support/ApakaLegalBulkMessenger/
├── data/apaka_legal.db
├── attachments/
├── backups/
├── wa_web_profile/
└── logs/counselreach.log
```
Passwords aur OAuth tokens automatically **macOS Keychain** me securely save hote hain!
