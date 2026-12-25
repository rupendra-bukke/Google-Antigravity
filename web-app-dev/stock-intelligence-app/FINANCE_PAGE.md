# Finance Page (owner-only)

Use this when you want to understand, set up, use, change or fix the **Finance** page in Trade-Craft.

The Finance page shows your personal finance dashboard inside the same app, under **Finance** in the left menu. The data stays in your private Google Sheet. The app only reads it.

Last updated: 2026-12-25

> This repo is public. Never put finance data, amounts, the Sheet ID, email addresses, the service account email or key contents in this file or anywhere in the repo. They live only in Render settings and in your Google account.

---

## 1) What the page shows

Seven tabs:

| Tab | What you see |
|-----|--------------|
| **Overview** | Headline numbers (monthly outflow, still to pay, overdue, open questions), a short gold summary (schemes, paid so far, gold so far, best way and chain within budget from the Gold Calculator, with a link to the Gold tab), a monthly split bar (EMIs, insurance, chits, loan interest), and a balance line |
| **EMI & Loans** | Every EMI and insurance with monthly amount, last EMI date and EMIs left. Loans with principal repaid, interest paid and what is still outstanding |
| **Chits** | Each chit set with instalments paid, overdue and upcoming, closed sets, and what is still to pay month by month |
| **School** | Total fees, paid, still to pay, and money paid to the school but not yet split between the children. Fees per child with status (Paid, Partial, Due). Every lump-sum payment to the school, grouped by academic year |
| **People** | Friend ledger with a running balance per person and what the balance means, family entries grouped as owed, received and kept separate, and debt settlements |
| **Gold** | Gold savings schemes, kept simple. One card per scheme with **by weight** and **by amount** side by side (chain grams each covers and what it is worth), which is better, a grams check (its own gold vs the grams its amount buys at the day's rate), and the 22K rate where by weight starts to win. Payments open under each card. Then "If you buy the chain now" from the Gold Calculator (best way, heaviest chain in budget, chain cost, extra cash, recommendation, each way of redeeming all schemes together), and the calculator's Open / Done checklist |
| **To Check** | Open questions from the Sheet's To Check tab, with the value the Sheet has now |

Top right: **Refresh** reads the Sheet again straight away. **Change PIN** changes your PIN. **Lock** locks the page now.

**Hidden and locked:**

- The **Finance** menu item shows only for accounts in `FINANCE_ALLOWED_EMAILS`. Other accounts don't see it at all.
- The first time, Finance asks you to **set your PIN** (4 to 8 digits, typed twice). After that it opens locked, and you enter your PIN to see the amounts.
- It locks again after **5 minutes** without a tap, click, key or scroll, as soon as you switch to another browser tab or app (or the screen turns off), and when you leave the Finance page.
- The server checks the PIN, so the lock can't be skipped from the browser. 5 wrong PINs lock the PIN screen for 15 minutes.

Memory trick:
- "Sheet is the truth, page is the view"

---

## 2) How it works end to end

```text
Google Sheet (private)
   │  shared as Viewer with one service account
   ▼
Render backend
   │  GET  /api/v1/finance/access  any login → {allowed} (menu item shows only if true)
   │  POST /api/v1/finance/set-pin owner, only while no PIN exists → saves hash, unlock token
   │  POST /api/v1/finance/unlock  owner + PIN → unlock token (15 min, memory only)
   │  POST /api/v1/finance/change-pin owner + unlock token + current PIN → new PIN
   │  POST /api/v1/finance/lock    owner → ends every unlock token at once
   │  GET  /api/v1/finance/data    owner + header X-Finance-Unlock:
   │  1. Supabase login check (any valid user)
   │  2. Owner check: email must be in FINANCE_ALLOWED_EMAILS
   │  3. PIN check: a valid unlock token for this login, else 423 Locked
   │  4. Reads all finance tabs in ONE Sheets API call (read-only)
   │  5. Keeps the result in memory for 60 seconds
   ▼
Vercel frontend  ── /finance page
   │  authedFetch sends your Supabase token
   │  financeCompute.ts turns rows into totals, due dates and flags
   ▼
Seven tabs on screen
```

Key points:

- **Read-only.** The service account has the `spreadsheets.readonly` scope and Viewer access. The app can never change the Sheet.
- **One call per read.** All tabs come back in one `values:batchGet` request, so a page load costs one Google API call.
- **60-second cache.** The backend reuses the last read for 60 seconds. **Refresh** skips the cache (`?refresh=true`).
- **No browser caching.** The route sends `Cache-Control: no-store`, so finance data is not kept by the browser.
- **Dates.** The backend asks Google for raw values. Any number in a column whose header contains "date" is turned into `yyyy-mm-dd`. Amount columns such as `Paid To Date (₹)` (header has "to date" or ₹) stay numbers.
- **Rows.** Row 1 of each tab is the header row. A row with an empty first cell is skipped.
- **Times** shown on the page ("updated at") are in IST.
- **PIN lock.** You set the PIN in the app. The backend keeps only a PBKDF2 hash of it, in Upstash Redis under the key `finance:pin_hash` (the same Redis the checkpoints use; one PIN for dev and prod when they share a Redis). `FINANCE_PIN_HASH` on Render, if set, wins over it. If Redis can't be reached, Finance stays locked and no PIN can be set. `/unlock` checks the PIN and returns a token signed with a random key that lives only in the running server. A deploy, a restart or Render waking from sleep makes a new key, so you just enter the PIN again. Wrong-PIN counts are kept in memory too.

### Code files

| File | Role |
|------|------|
| `backend/services/finance_sheet.py` | Tab list (`TABS`, `OPTIONAL_TABS`), Google sign-in with the service account, one-call read, missing optional tabs, 60s cache, date conversion |
| `backend/routers/finance.py` | Routes `access`, `unlock`, `lock`, `data` |
| `backend/services/finance_lock.py` | Set, check and change the PIN, unlock tokens, 5-tries limit, lock now |
| `backend/services/finance_pin_store.py` | Keeps the PIN hash in Upstash Redis; `FINANCE_PIN_RESET` picks a fresh key |
| `backend/scripts/make_pin_hash.py` | Optional: makes a `FINANCE_PIN_HASH` override on your own computer |
| `backend/services/auth_guard.py` | `require_finance_owner` / `is_finance_owner`: checks the email against `FINANCE_ALLOWED_EMAILS` |
| `backend/config.py` | Reads the `FINANCE_*` / `GOOGLE_*` settings |
| `backend/requirements.txt` | Adds `google-auth` and `requests` |
| `frontend/src/lib/financeCompute.ts` | All the maths: totals, overdue, due in the next 30 days, running balances, flags |
| `frontend/src/app/finance/page.tsx` | The page, the Set / Enter / Change PIN screens, auto-lock, and the seven tabs (Gold: `Gold`, `GoldSchemeCard`, `GoldAnswer`, `GoldChecklist`) |
| `frontend/src/lib/financeAccess.ts` | Asks `/access` once per login, so the menu knows whether to show Finance |
| `frontend/src/app/components/Sidebar.tsx` + `NavIcons.tsx` | The **Finance** menu item (owner only) and wallet icon |

---

## 3) One-time setup

Do this once per backend (dev and prod use the same Sheet and the same key).

### 3.1 Google Cloud

1. Open Google Cloud Console and pick (or create) a project.
2. **APIs & Services → Library →** enable **Google Sheets API**.
3. **IAM & Admin → Service Accounts → Create service account.** Give it a clear name (for example "finance reader"). It needs **no** project roles.
4. Open the service account → **Keys → Add key → JSON.** A key file downloads. Keep it safe and never commit it.
5. Copy the service account's email address (it ends in `iam.gserviceaccount.com`).

### 3.2 Google Sheet

1. Open your finance Sheet → **Share.**
2. Paste the service account email, choose **Viewer**, untick "Notify people", share.
3. Do **not** use "Anyone with the link" or "Publish to web".

### 3.3 Render (backend settings)

Add these on **both** services (`stock-intelligence-api-dev` and `stock-intelligence-api`):

| Variable | What it holds |
|----------|---------------|
| `FINANCE_SHEET_ID` | The long ID in the Sheet's link, between `/d/` and `/edit` |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | The whole JSON key file, pasted as one value |
| `FINANCE_ALLOWED_EMAILS` | Email(s) allowed to open Finance. Comma-separated, for example `a@example.com,b@example.com`. Must match the Supabase login email |

**Finance PIN:** nothing to add on Render. Open Finance and set your PIN there. The backend needs working `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` (already used for checkpoints) to save it.

Optional PIN settings:

| Variable | What it does |
|----------|--------------|
| `FINANCE_PIN_RESET` | Forgot your PIN? Set this to any new word (for example `reset1`, next time `reset2`). Finance then asks you to set a new PIN. Leave it as it is afterwards |
| `FINANCE_PIN_HASH` | Override: a PIN hash made on your own computer with `python scripts/make_pin_hash.py`. When set, it wins over the in-app PIN, and **Change PIN** is turned off |

### Forgot your PIN

Pick one:

1. **Render:** the service → **Environment** → add or change `FINANCE_PIN_RESET` to a word you haven't used before → **Save Changes**. After the redeploy, Finance shows "Set your Finance PIN".
2. **Upstash:** console → your database → **Data Browser** → delete the key `finance:pin_hash` (or `finance:pin_hash:<your reset word>` if you used `FINANCE_PIN_RESET`).

If dev and prod use the same Redis, a reset by key affects both. Never send your PIN in chat, GitHub or this repo. To change a PIN you still know, unlock Finance and press **Change PIN**.

Also on Render:

- `stock-intelligence-api-dev` → **Settings → Branch = `dev`** (so the dev backend follows the dev branch, as in `BRANCH_DEPLOY_FLOW.md`).
- `stock-intelligence-api` → **Branch = `main`**.

Saving a setting makes Render redeploy that service.

### 3.4 Supabase

- **Authentication → Sign In / Providers → turn off "Allow new users to sign up".** Any Supabase user passes the normal login check, so this keeps strangers from creating accounts. The owner check still blocks them from Finance either way.

### 3.5 Vercel

Nothing new. The page uses the existing `BACKEND_URL` (Preview → dev backend, Production → prod backend).

Memory trick:
- "Enable, Account, Key, Share, Settings" (E-A-K-S-S)

---

## 4) Day-to-day use

1. Edit the Google Sheet as usual (phone or desktop).
2. Open **Finance** in the app.
3. Changes show within about **60 seconds**, or straight away with **Refresh**.
4. Answer open questions in the Sheet's **To Check** tab (fill **Your Answer**, set **Status** to Done). The count on the page goes down.

You never need to redeploy for data changes. Redeploy only for code changes.

---

## 5) The Sheet contract

The code depends on **tab names** and **column headers**. Everything else (order of columns, extra columns, formatting, colours, extra tabs) can change freely.

Header matching is forgiving: case, spaces, punctuation and the ₹ sign are ignored. So `Monthly Amount (₹)` and `monthly amount` both match `Monthly Amount`.

### Tabs (must exist with these exact names)

| Key in code | Tab name in the Sheet |
|-------------|-----------------------|
| `friend` | `Friend Ledger` |
| `school` | `School Fees` |
| `schoolPayments` | `School Payments` (optional, see below) |
| `chitSets` | `Chit Sets` |
| `chitPayments` | `Chit Payments` |
| `emi` | `EMI` |
| `loans` | `Loans` |
| `loanPayments` | `Loan Payments` |
| `debts` | `Debt Settlements` |
| `family` | `Phupa` (shown on the page as "Family") |
| `toCheck` | `To Check` |
| `goldSchemes` | `Gold Schemes` (optional) |
| `goldPayments` | `Gold Scheme Payments` (optional) |
| `goldCalc` | `Gold Calculator` (optional) |

**Renaming or deleting any of these tabs breaks the whole read** (Google rejects the one combined request). Rename it back, or change `TABS` in `finance_sheet.py`.

The exceptions are the tabs listed in `OPTIONAL_TABS`: `School Payments` and the three Gold tabs. If one of them is missing, the backend looks up the Sheet's tab names (one small extra call, only when this happens), reads again without just the missing ones, and the page shows a "Missing tabs" note instead of failing.

### Columns the page reads

| Tab | Columns |
|-----|---------|
| EMI | EMI ID, EMI / Lender, Purpose, Type, Paid From Account, Monthly Amount, Total Loan Amount, Last EMI Date, EMIs Left, Status, Needs Check |
| Loans | Loan ID, Loan Name, Lender, Loan Type, Start Date, Original Principal, Principal Repaid, Interest Paid, Interest Rate (per month), Status, Needs Check |
| Loan Payments | Loan ID, Date, Type, Amount |
| Chit Sets | Chit Set ID, Chit Set, Monthly Payment, Total Commitment, Tenure (Months), Last Instalment Date, Prize Taken, Needs Check |
| Chit Payments | Payment ID, Chit Set ID, Instalment No, Expected Amount, Paid Amount, Due Date |
| School Fees | Fee ID, Child, Grade, Academic Year, Fee Type, Amount Due, Paid Amount, Due Date, Needs Check |
| School Payments | Payment ID, Date, Academic Year, Amount, Payment Method, Split Note, Needs Check |
| Friend Ledger | Transaction ID, Date, Date Is Approx, Person, Type, Description, Credit, Debit, Needs Check |
| Phupa (Family) | Entry ID, Date, Description / Category, Amount Due, Amount Received, Needs Check |
| Debt Settlements | Debt ID, Bank / Lender, Liability Type, Settlement Amount, Paid Amount, Settlement Date, Payment Status, Closure Status, No-Dues Status, Needs Check |
| To Check | Check ID, Sheet, Row ID, Field, Value Now (best guess), Question, Your Answer, Status |
| Gold Schemes | Scheme ID, Scheme, Start Date, Maturity Date, Monthly, Months, Paid So Far, Gold So Far (g), Status, Final Amount, Final Gold (g), Amount Buys (g), By Weight: Chain (g), By Weight: Value, By Amount: Chain (g), By Amount: Value, Better Option, Use In Purchase, Chosen Option, Redeemed Date, Notes |
| Gold Scheme Payments | Payment ID, Scheme ID, Instalment No, Instalments Covered, Paid Date, Gold Rate (₹/g), Amount, Weight (g), Status, Notes, Needs Check, Check Note |
| Gold Calculator | Item, Value (columns A and B, one label per row, see below). The scheme table from column D is not read; the page takes those numbers from Gold Schemes. `Gold Helper` is not read |

Headers with a unit, like `Gold So Far (g)` or `Gold Rate (₹/g)`, must keep the `(g)` part (only `₹` is ignored when matching).

A missing column does not crash the page. Its value is read as empty or 0, so totals can quietly go wrong. Check the numbers after renaming a header.

### Values the maths looks at

| Column | Rule |
|--------|------|
| Needs Check | Anything starting with "Y" (Yes, Y, yes) counts as flagged |
| EMI → Type | `Insurance` is counted as insurance, everything else as EMI |
| EMI / Loans → Status | `Closed` drops it from monthly outflow. Empty means Active |
| Loan Payments → Type | Text containing "principal" adds to principal repaid. Text containing "interest" adds to interest paid. If a loan has payments here, these replace the Principal Repaid / Interest Paid columns on Loans |
| Loans → Interest Rate (per month) | `1.5` and `0.015` both mean 1.5% |
| Chit Payments | Paid when Paid Amount ≥ Expected Amount. Overdue when the due date has passed and it is not fully paid. Due soon = within 30 days |
| Chit Sets | A set is shown as Closed when it has instalment rows and nothing is left to pay. Otherwise it shows the next unpaid due date |
| Chit Payments → still to pay by month | Unpaid instalments are grouped by month and joined into runs of back-to-back months with the same total (for example "Jan to Aug, same amount each month") |
| Friend Ledger → Credit / Debit | Credit = money spent for you or received by you. Debit = money you paid back, gave, or adjusted. Balance = credit minus debit. A negative balance means you paid more than you owed |
| Friend Ledger → Date | Rows may have no date (for example opening adjustments). An undated row keeps its place in Sheet order and uses the date of the row above it for the running balance |
| Phupa (Family) | A row with Amount Due is "owed to you", a row with Amount Received is "received", and a row with neither is shown as "kept separate" with its notes and is not counted. Text numbers such as "2500" are read as numbers |
| School Fees → Paid Amount | The school's split of your lump sums onto that fee row. Per child: paid = sum of these, remaining = Amount Due minus Paid Amount |
| School Payments | One row per lump sum you paid the school. For each academic year that has payments here: not yet split = payments minus the Paid Amount on that year's fee rows. "Still to pay" for school = fee balances minus any not-yet-split money. Years with no payment rows are ignored. Negative means the school split more than the payments listed (a payment is missing from this tab) |
| To Check → Status | Starts with Done, Closed, Resolved or Fixed = answered. Anything else (or empty) = open |
| Gold Schemes | One row per scheme, any number. A new row shows as a new card with no code change. Status `Redeemed` moves the scheme to a short Redeemed list. Use In Purchase not Yes shows "Not counted in the purchase". Chain grams, values and Better Option come from the Sheet's formulas; if Better Option is empty, the higher value wins. The grams check compares Final Gold with Amount Buys (grams the final amount buys at the day's rate): more own gold means weight is better, otherwise amount. It is hidden if Amount Buys is empty. The break-even rate is By Amount: Value ÷ Final Gold |
| Gold Scheme Payments | Linked to a scheme by Scheme ID, shown under "Show payments" on its card. Status starting with "Paid" counts as paid; anything else is still to come. One row may cover several instalments (Instalments Covered). Rows with Needs Check = Yes show their Check Note |
| Gold Calculator | Read by the label in column A, not by cell address, so rows can move. A label with no small letters and no number next to it starts a section (INPUTS, ANSWER). Rows whose value is `Open` or `Done` make the checklist. The value's format comes from the label: `₹` money, `(%)` percent, `(g)` grams, "date" a date. The answer card looks for these labels: Best option, Scheme value used (₹), Max chain within budget (g), Total chain cost (₹), Chain weight (g), Extra cash needed (₹), Extra cash budget (₹), Within budget?, Recommendation, All by weight (₹), All by amount (₹), Best per scheme (₹), Your chosen options (₹), 22K rate (₹/g), Rate source, Purchase date, Separate choice per scheme allowed?. Renaming one shows "-" there; "Show all calculator rows" still lists every row |
| Any "date" column | Use real Sheet dates, not text, so they convert cleanly |

### Safe vs needs a code change

| Change in the Sheet | Code change? |
|---------------------|--------------|
| Add, edit or delete rows | No |
| Add a new column the page does not use | No |
| Reorder columns | No |
| Add a new tab the page does not use | No |
| Change formatting, colours, formulas | No |
| Rename a header the page reads | **Yes** (or keep the old name) |
| Rename or delete a tab in the list above | **Yes** (or rename it back) |
| Want a new tab or column shown on the page | **Yes** (see section 6) |

---

## 6) Adding a new tab or column to the page

Work on `dev` as usual (`BRANCH_DEPLOY_FLOW.md`).

### New column on an existing tab

1. Add the column in the Sheet.
2. In `frontend/src/lib/financeCompute.ts`, read it with `get(row, "Header Name")` (use `num(...)` for amounts). Add it to the matching type and summary.
3. Show it in the right tab component in `frontend/src/app/finance/page.tsx`.
4. No backend change: the backend already sends every column of each tab.

### New tab

1. Add the tab in the Sheet (row 1 = headers).
2. In `backend/services/finance_sheet.py`, add one line to `TABS`, for example `"travel": "Travel"`.
3. In `financeCompute.ts`, add the key to `FinanceData` and compute what you need.
4. Show it in `page.tsx` (an existing tab, or a new entry in the tab list at the top of the file).
5. Push to `dev`, test, then release.

Keep it free-tier safe: still one Sheets call per read, still cached.

---

## 7) Release flow for Finance changes

Same as every feature (`BRANCH_DEPLOY_FLOW.md`, `RELEASE_RUNBOOK.md`):

1. `git checkout dev` and `git pull origin dev`.
2. Make the change, commit, `git push origin dev`.
3. Check the dev app badge shows `DEV | <new sha>`. If it is stuck, see section 4.1 of `BRANCH_DEPLOY_FLOW.md` (Vercel rate limit).
4. Test Finance on the dev app with your account (it should ask for your PIN), and check another account doesn't see Finance in the menu and gets "This page is not available for this account." at `/finance`.
5. If you added a backend setting, add it on the **prod** Render service before releasing. (The PIN lock needs no new setting, only working Upstash Redis settings.)
6. Open a PR `dev -> main`, review, merge. Add the CHANGELOG entry and bump the version as usual.

---

## 8) Troubleshooting

| What you see | Likely cause | Fix |
|--------------|--------------|-----|
| "This page is not available for this account." | Your login email is not in `FINANCE_ALLOWED_EMAILS`, or the list is empty | Add the email on that Render service (exact login email, comma-separated) |
| "Finance data source is not configured." | `FINANCE_SHEET_ID` or `GOOGLE_SERVICE_ACCOUNT_JSON` missing on that service | Add both on Render (dev and prod are separate) |
| "Finance data source is not configured correctly." | The JSON key was pasted broken (cut off, extra quotes) | Paste the whole key file again as one value |
| "Google Sheets refused access. Check the Sheet is shared with the service account." | Sheet not shared with the service account, wrong Sheet ID, or Sheets API not enabled | Share as Viewer, check the ID, enable the API |
| "Google Sheets returned an error. Please retry." | Usually a tab in the list was renamed or deleted | Rename it back, or update `TABS` |
| "Could not reach Google Sheets. Please retry." | Network hiccup | Press Refresh |
| Page loads slowly or fails the first time | Render free tier was asleep (cold start, about a minute) | Wait and press Refresh |
| A total looks wrong | A header was renamed, a date is stored as text, or a Status/Type value is spelled differently | Check section 5 |
| "Missing tabs in the Sheet: …" banner | Google returned fewer tabs than expected | Check the tab names in section 5 |
| No **Finance** in the menu, though you are the owner | `/access` said no: your email is not in `FINANCE_ALLOWED_EMAILS`, or the server was asleep when you logged in | Check the setting, then reload the app |
| "Could not reach the PIN store (Upstash Redis)…" | `UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` missing or wrong on that Render service | Copy the working values from the other service, or from the Upstash console (REST API section) |
| "The saved Finance PIN is not valid…" | A broken value in Redis or in `FINANCE_PIN_HASH` | Reset the PIN (section 3.3, Forgot your PIN) |
| "A PIN is already set…" on the Set screen | A PIN was set from another device or on the other service | Enter that PIN, or reset it |
| No **Change PIN** button | The PIN comes from `FINANCE_PIN_HASH` on Render | Remove that setting to manage the PIN in the app |
| "Wrong PIN. N tries left." | Typo, or the hash on this service was made from another PIN | Try again, or make a new hash |
| "Too many wrong PINs. Try again in … minutes." | 5 wrong PINs in a row | Wait 15 minutes (a redeploy also clears it) |
| "Your unlock ran out. Enter your PIN again." | The 15-minute unlock ended, or the server restarted | Enter the PIN again |
| Finance works on prod but not dev (or the other way) | Settings differ between the two Render services, or dev is not on branch `dev` | Compare settings and the branch on both services |

Quick backend checks:

- Dev API health: `https://stock-intelligence-api-dev.onrender.com/health`
- Prod API health: `https://stock-intelligence-api.onrender.com/health`
- `GET /api/v1/finance/data` without a login should return **401** (when `AUTH_REQUIRED=true`). With a non-owner login it should return **403**. With the owner login but no unlock token it should return **423**.

---

## 9) Security notes

- **Three locks:** a valid Supabase login, an email in `FINANCE_ALLOWED_EMAILS`, and the Finance PIN. With no list set, nobody gets in.
- **Setting the PIN:** only the allowed account can, and only while no PIN exists (Redis `SET NX`). If Redis can't be read, the server refuses rather than treating it as "no PIN". Until you set a PIN, anyone using your logged-in session could set one, so set it soon after release.
- **PIN:** only a PBKDF2 hash (300,000 rounds, random salt) is stored, in Upstash Redis (or `FINANCE_PIN_HASH` on Render). Changing it needs an unlock and the current PIN. The server checks it, allows 5 wrong tries, then waits 15 minutes. Unlock tokens last 15 minutes at most, live only in the page's memory (not in browser storage), and **Lock** ends them on the server too.
- **Menu:** other accounts don't see Finance. The `/access` route tells them only `allowed: false`.
- **Read-only access:** Viewer on one Sheet, read-only scope. The app cannot edit or delete anything in Google.
- **Secrets live only in Render.** Never in the repo, `.env.example` (placeholders only), GitHub issues or PR text.
- **Keep Supabase sign-ups off.**
- **Rotate the key** if it is ever exposed: create a new JSON key, paste it into `GOOGLE_SERVICE_ACCOUNT_JSON` on both services, then delete the old key in Google Cloud.
- **Stop access completely:** remove the service account from the Sheet's sharing, or disable the service account.
- **No finance files in this repo.** Keep workbooks in Google Drive, not in any branch (the repo is public).
- **Browser:** responses are `no-store`, so the browser does not keep a copy.

Memory trick:
- "Login + List + PIN + Viewer = safe"
