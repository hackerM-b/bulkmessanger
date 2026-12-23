# CounselReach — Quick User Guide

## 1. Import Contacts from Excel / CSV
1. Open **Contact Lists** and click **Import Excel / CSV**.
2. Drop or browse for `.xlsx`, `.xls`, or `.csv` files (a sample workbook is provided in `samples\sample_contacts.xlsx`).
3. When multiple sheets exist, choose the desired worksheet.
4. Review the automatic column mapping (e.g. `Advocate Name → Name`, `Mobile Number → Phone`, `Email Address → Email`). Override any column manually or keep custom columns (like `College`, `Specialization`, `Registration Number`) for personalization.
5. Inspect validation counts (valid/invalid emails, phones, duplicates, missing names) and click **Import Contacts**.

## 2. Dynamic Personalization in Message Studio
1. Open **Message Studio** and select your **Excel Contact List**.
2. Click any chip in **Available Excel Fields** (e.g., `[Name]`, `[Experience]`, `[City]`, `[Registration Number]`) to insert it directly at the cursor position. Both `[Field]` and `{{Field}}` syntax are supported.
3. Switch between **WhatsApp Composer** and **Email Composer** (with full rich-text HTML formatting: bold, italic, underline, headings, bullet/numbered lists, hyperlinks, alignment).
4. Use **Import TXT / DOCX / PDF** to bring in existing drafts.
5. Choose any contact in **Preview Recipient** to instantly inspect their exact personalized message.
6. Validation banners warn about unknown placeholders or missing values—CounselReach blocks sending raw unresolved placeholders.

## 3. Attach Files
Use **Attachments** (drag & drop or browse) to add `PDF`, `DOCX`, `DOC`, `TXT`, `JPG`, `JPEG`, or `PNG` files. Oversized or unsupported files are explicitly rejected with clear channel-limit notices (Email: 20 MB/file, WhatsApp images: 5 MB, WhatsApp documents: 100 MB).

## 4. Launch & Monitor a Campaign
1. Click **New Campaign** to follow the 10-step guided wizard (Name → List → Channels/Order → WhatsApp Message → Email Message → Dynamic Field Validation → Attachments → Scheduling & Limits → Recipient Previews → Confirm & Launch).
2. Track every recipient's independent **Email** and **WhatsApp** status live in **Campaigns & Live Monitor**.
3. Use **Start**, **Pause**, **Resume**, **Stop**, **Retry Failed**, and **Export Report** (`.xlsx` / `.csv`).
4. Interrupted campaigns recover safely into `paused` / `pending` state when CounselReach restarts.
