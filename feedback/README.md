# PhysioLens – Feedback Form

A professional, self-contained feedback form backed by **SQL Server (SSMS)** and served by a lightweight **Node.js / Express** API.

---

## Project structure

```
feedback/
├── index.html          ← Feedback form (UI)
├── style.css           ← Styles
├── form.js             ← Client-side validation & fetch
├── server.js           ← Express API (POST + GET /api/feedback)
├── package.json
├── .env.example        ← Copy to .env and fill in your DB credentials
└── db_setup.sql        ← Run once in SSMS to create table + stored procs
```

---

## Prerequisites

| Tool | Version |
|------|---------|
| Node.js | ≥ 18 |
| SQL Server | 2017 / 2019 / 2022 or SQL Server Express |
| SSMS | any recent version |

---

## Setup – Step by step

### 1 · Create the database (SSMS)

1. Open **SQL Server Management Studio**.
2. Connect to your SQL Server instance.
3. Open `db_setup.sql` (File → Open → File…).
4. Click **Execute** (F5).

This creates:
- Database `PhysioLensDB`
- Table `Feedback`
- Stored procedure `usp_InsertFeedback`
- Stored procedure `usp_GetAllFeedback`

---

### 2 · Configure environment variables

```bash
# In the feedback/ folder
copy .env.example .env
```

Edit `.env` and set your SQL Server credentials:

```env
PORT=3000
DB_SERVER=localhost          # or DESKTOP-XYZ\SQLEXPRESS
DB_PORT=1433
DB_NAME=PhysioLensDB
DB_USER=sa
DB_PASSWORD=YourPassword
```

> **Tip – Windows Auth instead of SQL Auth?**  
> In `server.js` → `dbConfig`, remove `user` / `password` and add:
> ```js
> options: { trustedConnection: true, ... }
> ```

---

### 3 · Install dependencies & start

```bash
cd feedback
npm install
npm start
```

The server starts at **http://localhost:3000**.  
Open that URL in your browser to see the feedback form.

For auto-reload during development:

```bash
npm run dev
```

---

## API reference

### `POST /api/feedback`

Submit a feedback entry.

**Request body (JSON)**

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| fullName | string | ✔ | 2–100 chars |
| email | string | — | validated if provided |
| rating | number | ✔ | 1–5 |
| category | string | ✔ | UI · Accuracy · Performance · Features · General · Other |
| comments | string | — | max 1 000 chars |
| wouldRecommend | boolean | — | defaults to `true` |

**Success response `201`**

```json
{ "success": true, "message": "Feedback submitted successfully.", "feedbackId": 7 }
```

**Validation error `400`**

```json
{ "success": false, "errors": ["Full name is required (min 2 chars)."] }
```

---

### `GET /api/feedback`

Returns all feedback records (most recent first).  
Use this in SSMS or connect it to a simple admin page.

---

## Feedback table schema

| Column | Type | Notes |
|--------|------|-------|
| FeedbackID | INT IDENTITY | Primary key |
| FullName | NVARCHAR(100) | Required |
| Email | NVARCHAR(150) | Nullable |
| Rating | TINYINT | 1–5 |
| Category | NVARCHAR(50) | Required |
| Comments | NVARCHAR(1000) | Nullable |
| WouldRecommend | BIT | 1 = Yes, 0 = No |
| SubmittedAt | DATETIME2 | UTC, auto-set |

---

## View responses in SSMS

```sql
USE PhysioLensDB;
EXEC usp_GetAllFeedback;

-- or query directly
SELECT * FROM Feedback ORDER BY SubmittedAt DESC;
```

---

## Security notes

- Rate limiting: 20 requests / IP / 15 minutes (configurable in `server.js`).
- All inputs are sanitised and length-capped before hitting the database.
- Parameterised queries via `mssql` — no SQL injection risk.
- Store real credentials only in `.env`, which is excluded from source control.
