# CounselReach — API & Security Configuration Guide

All credentials, OAuth refresh tokens, and access tokens are stored securely in **Windows Credential Manager** (via `keyring`), with an encrypted Windows **DPAPI** fallback inside `%LOCALAPPDATA%\CounselReach\auth\`. Secrets are never stored in plain text inside SQLite.

## 1. Execution Modes
- **Dry-Run Simulator (Default):** Safe local verification mode. All simulated deliveries are explicitly tagged with `SIMULATED-` message IDs so they can never be mistaken for real messages.
- **Live Dispatch:** Uses your configured, authorized official APIs below.

## 2. Official Meta WhatsApp Business Cloud API
1. Create a Meta App with the **WhatsApp** product in [Meta for Developers](https://developers.facebook.com/).
2. Generate a permanent **System User Access Token** with `whatsapp_business_messaging` and `whatsapp_business_management` permissions.
3. Open **CounselReach → Integrations → Meta WhatsApp Business Cloud API**.
4. Enter:
   - **Phone Number ID**
   - **WhatsApp Business Account ID (WABA ID)** (required for template sync)
   - **Graph API Version** (default: `v21.0`)
   - **Access Token**
5. Click **Save Credentials**, then **Test Connection**.
6. Click **Sync Approved Templates** to pull approved business-initiated templates into **Templates**.

> Note: Meta enforces policy rules requiring approved templates when initiating conversations outside the 24-hour customer service window. CounselReach uses official Graph API endpoints only and never automates WhatsApp Web.

## 3. Official Gmail API (OAuth 2.0)
1. Open [Google Cloud Console](https://console.cloud.google.com/), create a project, and enable the **Gmail API**.
2. Configure the **OAuth Consent Screen** (add your Google account as a test user if Internal/Testing).
3. Create **Credentials → OAuth client ID → Desktop app** and download `client_secret.json`.
4. Open **CounselReach → Integrations → Gmail API (OAuth 2.0)**.
5. Click **Upload client_secret.json**, then **Authorize Google Account** to sign in via your browser.
6. Click **Test Connection** to verify.

## 4. Official Microsoft Graph API (Optional — Outlook / M365)
1. In **Microsoft Entra / Azure Portal**, register a **Public Client / Native** app with delegated permissions `Mail.Send` and `User.Read`.
2. Enter your **Client ID** and **Tenant ID** (`common` for multi-tenant/personal or your organization tenant ID) under **Integrations → Microsoft Graph API**.
3. Click **Authorize Microsoft 365**, then **Test Connection**.

## 5. Rate Limiting & Compliance Defaults
Configure deterministic provider-compliant send rates under **Settings → Rate Limiting & Reliability Defaults** (no randomized evasion timing is used).
