# ClearPath Review

A review workbench for ClearPath Financial's compliance marketing team, replacing the Excel and email process that's slowing launches.

**Live demo: https://app-production-b8230f7c.up.railway.app** · pick a person to start · "Reset demo" (top right) restores the sample data.

## Summary
- **What:** one place where marketing is submitted, pre-checked, reviewed, fixed and approved, with the full history.
- **Who:** compliance reviewers, internal marketers and affiliate partners. Each sees only what their role should, and nobody reviews their own work.
- **Why it raises throughput:** every submission arrives complete; ClearPath's rules flag likely problems on the exact words before a reviewer opens it; and a resubmission shows only what changed, with earlier decisions carried over.
- **Built:** FastAPI and Postgres, React and TypeScript, deployed on Railway. 350 backend tests against a real database and 111 frontend tests, both run in CI (GitHub Actions), plus an end-to-end check against the live site.

## Try it in 2 minutes
The demo has 13 sample submissions with real history ([Sample data](#sample-data)).

1. **Pick Maya Chen (Compliance reviewer).** Home shows what needs her now: 2 overdue, 4 launching in 3 days and not approved, 1 updated since she reviewed, and the **recurring issues** compliance keeps confirming, by rule and by partner.

   ![Maya's home: 2 overdue, 4 launching in 3 days, 1 updated since she reviewed, 6 to review, and recurring issues by rule and by partner](docs/screenshots/home-reviewer.png)
2. **Open "Updated since you reviewed".** Taylor's comparison page came back as v2. "What changed" shows only the edits; Maya's earlier decision on the unchanged "Limited time offer" was **carried over**, so Approve is already enabled. Approve it.

   ![Taylor's comparison page at v2: what changed since Maya's review, and her "not an issue" decision on "Limited time" carried over, so Approve is enabled](docs/screenshots/what-changed.png)
3. **Open "LendFinder personal loan landing page"** from the queue. Each flagged phrase is highlighted and numbered next to its flag, with the rule, the reason and a suggested fix. Mark one **Confirm issue** and another **Not an issue…** (a reason is required). Approve stays disabled and says why ("3 flags still open."). Request changes with a note.

   ![The LendFinder landing page: three flagged phrases highlighted and numbered, next to flags with the rule, the reason and a suggested fix](docs/screenshots/review-flags.png)
4. **Switch person to Sam Ortiz (LendFinder).** Sam sees the request, the confirmed issues and the note, but not the internal reasons. Use **"View as"** to switch to RateScout: same person, a different partner's work only.
5. **Pick Jordan Lee (Compliance reviewer)** and open "Rewards card social post": Jordan wrote it, so every review action is disabled with "You can't review your own work."

## The problem and why this product
ClearPath sells personal loans, credit cards and mortgage prequalification online, through its own marketing and affiliate partners. Compliance reviews all of it in Excel and email, and that has become the bottleneck for growth. The goal is **throughput**: more reviews finished, in fewer rounds, by the same team.

**Throughput = reviewer hours ÷ (time per review × rounds per piece)**, plus the time lost around reviews. Software can cut each part:

| Lever | What Excel and email cause | What the product does |
|---|---|---|
| Time lost around reviews | Submissions missing the product, channel or launch date | Structured intake with required fields |
| Time lost around reviews | Status buried in a spreadsheet; urgent pieces found late | Home cards and a queue sorted by launch date, overdue first |
| Time per review | The same rules checked from memory every time | An automatic pre-check that flags the exact words, with the rule and a fix |
| Rounds per piece | Vague feedback, wrong fixes | Confirmed issues with suggested fixes; a required note when requesting changes |
| Rounds per piece | Resubmissions re-read in full | "What changed" between versions; decisions on unchanged words carry over |
| Rounds per piece (next quarter) | The same partner makes the same mistake again | Recurring issues by rule and partner, for coaching |

Assumptions: reviewers, internal marketers and affiliate partners all use the product, and affiliates are a large share of the volume; most issues in this kind of marketing repeat (rates without an APR, promises of approval, "pre-approved", missing disclosures), so many can be caught automatically; and **a person always decides**: the product speeds reviewers up and never approves anything by itself.

## What's in it
- **Home** (`/home`): one card per "what needs me now?", each opening the queue filtered to exactly that list. Reviewers: overdue, launching in 3 days and not approved, updated since you reviewed, to review, and recurring issues from the last 30 days. Marketers and partners: needs your changes, in review, launching in 3 days.
- **Queue** (`/submissions`): tabs with counts (Needs review / Waiting on submitter / Done, worded for submitters as Needs your changes / In review / Done), and filters for launch date, product, channel, partner and "updated since you reviewed". Every filter lives in the URL, so back, refresh and shared links work.
- **Submit** (`/submissions/new`): required fields checked first; the new submission opens with its pre-check flags already listed, so the submitter can fix "5.99%" before a reviewer looks.
- **Review** (`/submissions/:id`): the copy exactly as written, flagged phrases highlighted and numbered (color is never the only signal), and per flag **Confirm issue** / **Not an issue…** / Reopen, saved on each click. Approve, request changes or reject, with a note the submitter sees and an internal one they don't. Disabled buttons give the server's reason.
- **Fix and resubmit:** the submitter edits on the same page and saves a new version; the pre-check runs again, decisions on unchanged words carry over, and reviewers see "what changed" since they last looked. A rejected submission can be started again from its copy.
- **Roles:** "Choose who you are" stands in for login; people with several roles (Jordan is a marketer and a reviewer; Sam works for two partners) switch with "View as". The server checks every request.
- **History:** every decision, with who, when and the notes, in an append-only audit trail.

## Key decisions and trade-offs
- **A person decides every flag, and approves every piece.** Even copy with nothing flagged needs a reviewer's approval. The pre-check saves time; it doesn't replace judgment.
- **Rules, not AI, for the pre-check.** Rules are predictable, explainable and point at exact characters, which a reviewer can trust and a test can pin down. An AI second pass for rewording the rules miss is the first thing I'd add, as suggestions a person still decides.
- **Lean toward over-flagging.** A wrong flag costs one click ("Not an issue…", with a reason); a missed one costs a violation.
- **Approve only when every flag is "not an issue".** A confirmed issue is a problem to fix, so the path is "request changes", not "approve anyway".
- **Versions are never edited.** Changing the copy saves a new version and runs the pre-check again. Decisions carry over only when the same rule flags the same words at the place they moved to, so a decision never jumps to a different occurrence.
- **The server is the source of truth.** Permissions live in one module; the screens show its answers (with reasons) instead of re-deriving them. A home card's number comes from the same query as the list it opens, so they can't disagree.
- **Affiliates are first-class.** A partner sees only its own submissions; anything else is the same 404 as a missing id. They see feedback, but not internal notes or why a flag was set aside.
- **Nobody reviews their own work**, checked by person rather than role, so switching to a reviewer role doesn't get around it.
- **Plain words over status codes.** "Accept" read as "this copy is acceptable", the opposite of what it meant, so the buttons say "Confirm issue" and "Not an issue".
- **Out of scope:** real login (the picker stands in for SSO), images and files (text only), notifications, a rules editor, and real regulatory coverage.

## What the rules can't catch
The rules are **illustrative examples, not legal advice**; in real life compliance owns the list. They match patterns, so they miss:
- **Rewording:** "approval is basically a sure thing" isn't "guaranteed approval".
- **Facts and context:** whether 5.99% is a real rate, whether an end date is real, or whether a disclosure is the approved wording rather than just containing its key phrase.
- **Anything that isn't text:** images, video, audio, layout (a disclosure in tiny grey type).
- **Rules outside the list:** state-specific requirements, comparisons with competitors, fair-lending tone.

The "same sentence" checks are also approximate: an APR in the same sentence about a different number satisfies the rule.

## What production would need
- **Sign-in:** SSO, with an `HttpOnly` cookie session and roles from the company directory; partner access managed by ClearPath.
- **Notifications:** email or Slack when something is waiting on you, and reminders before a launch date.
- **Rules owned by compliance:** versioned and tested, editable without a code release.
- **Files:** PDFs and images, with text extraction, so the pre-check covers what partners actually send.
- **Hardening:** a plain "Not found" page (the demo's hint about switching roles goes); `/api/health` answers only "ok" (it shows the database version today); API docs (`/docs`, `/openapi.json`) off or behind sign-in.
- **Deploys:** a merge to `main` deploys automatically once CI passes (today it's `railway up` from `main`).
- **Operations:** monitoring and error tracking, backups, rate limiting, audit export and retention, and pagination once the queue is long.

## What I'd build next
1. **AI second pass:** suggestions for rewording the rules miss, marked as such and decided by a person like any flag.
2. **Assignment:** claim a submission, so two reviewers don't open the same one.
3. **Throughput history** on home: time to decision and rounds per piece over time, to show the product is working.
4. **Withdraw:** the status exists; the action doesn't yet.
5. **Version picker:** compare any two versions, not only "since you last reviewed".
6. **First-visit tour** per role, and **bulk "Confirm selected"** for pieces with many flags.

## How I built it
I started from the brief and wrote the plan down first: the throughput levers, what's in and out of scope, the data model, the permission rules and the edge cases (an update during review, a decision on an outdated view, the same person in two roles). Then I built it in checkpoints, each a pull request with commits that pass on their own ([all pull requests](https://github.com/npodbere/clearpath-review/pulls?q=is%3Apr)):

- foundation: scaffolding, data model, sign-in and roles
- the pre-check rule engine, the submissions API, review decisions and the review screen
- the queue, the submit form, and the deploy (early, so the live site existed from the middle on)
- versions with carry-over and "what changed", the home page and recurring issues, the sample data, and the wording pass
- the README, a polish pass from clicking through the live site, and CI

Each pull request was tested (backend against a real Postgres, including the permission and concurrency guards; frontend with React Testing Library), reviewed by an automated reviewer whose comments I checked against the code before fixing, and the deployed site was checked end to end with a script.

---

# Reference

## Stack
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL
- **Frontend:** React + TypeScript, built with Vite, with React Router and Radix primitives (unstyled, accessible menus and dialogs). Styling is **SCSS Modules** (styles scoped per component) on top of one set of design tokens (`src/scss/_tokens.scss`). No CSS framework: the look is a dense, neutral work tool, with color reserved for meaning (red for open issues, amber for overdue, green for approved).
- **Production:** one service on Railway: FastAPI serves the API under `/api` and the built React app for everything else, with Railway Postgres

## Run it locally
Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22, Docker.

```bash
# 1. Database (Postgres 17 on localhost:5433)
docker compose up -d --wait db

# 2. Tables and sample data, then the API on http://localhost:8000 (interactive docs at /docs)
cd backend
cp .env.example .env            # local settings: development mode, demo sign-in on
uv sync
uv run alembic upgrade head     # create or update the tables
uv run python -m app.seed       # sample people, roles and submissions (safe to re-run; resets the data)
uv run uvicorn app.main:app --reload

# 3. UI on http://localhost:5173 (forwards /api to the API)
cd frontend
npm install
npm run dev
```

Tests:
- Backend: `cd backend && uv run pytest`. They use a separate `clearpath_test` database, created and migrated from scratch on each run, so they never touch the sample data. Most use the first three sample submissions; `test_seed.py` checks the full set.
- Frontend: `cd frontend && npm test` (Vitest and React Testing Library; the API is stubbed, so no servers are needed).
- CI: GitHub Actions (`.github/workflows/ci.yml`) runs both on every pull request and on `main`: the backend tests against a Postgres 17 service, and the frontend's lint, tests and production build.

Frontend layout: all styles live in `frontend/src/scss/` (tokens, mixins and global styles at its root; module files in `scss/components/` and `scss/pages/`, mirroring the code). Tests sit next to the code they test, in a `tests/` folder (e.g. `components/tests/`); shared test setup is in `src/tests/`.

If a VPN firewall blocks Docker's bridge network on Linux (the database accepts a connection and drops it), use the host-network override: `COMPOSE_FILE=docker-compose.yml:docker-compose.hostnet.yml docker compose up -d --wait db`.

## Deploy (Railway)
**Live demo: https://app-production-b8230f7c.up.railway.app** (pick a person to start; "Reset demo" restores the sample data).

One Docker image (`Dockerfile`): stage 1 builds the React app, stage 2 is the API with that build, run as an unprivileged user. FastAPI serves `/api` and the app, so production is one service and one URL. `railway.json` builds from the Dockerfile, checks `/api/health` and restarts on failure.

Each start runs `alembic upgrade head`, then `python -m app.seed --if-empty` (sample data only when the database has no people yet, so a restart or redeploy never wipes the demo), then `uvicorn` on Railway's `$PORT`.

```bash
railway login
railway init --name clearpath-review   # once: create the project and link this folder
railway add --database postgres        # once: Railway Postgres
# once: the app service, with its settings
railway add --service app \
  --variables ENVIRONMENT=production --variables DEMO_MODE=true \
  --variables 'DATABASE_URL=${{Postgres.DATABASE_URL}}' \
  --variables "JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
railway service app                    # link this folder to the app service
railway up --ci --service app          # build and deploy the local folder (also every redeploy)
railway domain --service app           # once: the public URL
```
`railway up` uploads the folder as it is, committed or not, so deploy from an up-to-date `main`. Rotate the secret with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))' | railway variable set --service app --stdin JWT_SECRET`.

Run the production image locally: `docker compose --profile app up --build`, then http://localhost:8080. With the VPN override, also add `docker-compose.hostnet.yml`, as for the database.

## Sign-in and settings
There's no login screen in this demo: you pick a person, but the API checks every request as if login were real.

1. `GET /api/memberships` (open): the "Choose who you are" list. Names and roles only, no emails.
2. `POST /api/session` with `{"user_id": …}` (open): returns a signed token (JWT, HS256, 8 hours). It contains only the person's id and times.
3. Every other request sends `Authorization: Bearer <token>` (who you are) and `X-Membership-Id` (which of your roles you're using). The server checks the signature and expiry, then that the role belongs to that person, on every request.

Errors have a readable `detail` and a stable `code`: 401 `sign_in_required` / `invalid_session` / `session_expired`, 422 `role_required`, 403 `role_not_yours` (the same answer whether the role doesn't exist or isn't yours, so ids can't be probed) and 403 `wrong_role`.

The session is per browser tab (`sessionStorage`), so one tab can be the reviewer and another the marketer; when the token expires or is rejected, you're back at the picker with the reason. The demo stores the token where page scripts can read it, and sends it as the bearer header.

Steps 1 and 2 and the demo reset exist only with `DEMO_MODE` on; without it they answer 404. The demo's honest limit: anyone can pick any person.

**In production**, SSO replaces steps 1 and 2 and the token moves into an `HttpOnly`, `Secure`, `SameSite=Lax` session cookie, so page scripts (or an injected script) can't read it. The API reads that cookie itself (no gateway in between): the one server-side change is `get_current_user` in `app/auth.py` taking the token from the cookie instead of the `Authorization` header, plus a CSRF check on requests that change data, because a cookie is sent automatically. The frontend stops storing a token and sends requests with credentials. `X-Membership-Id` stays a header (it names a role, it isn't a secret), and everything after the token is read stays the same: the signature and expiry check, the role check against the database, and every permission.

| Setting | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local Docker Postgres | Railway sets it |
| `ENVIRONMENT` | `production` | Only `development`, `dev`, `local` or `test` relax the production checks. A missing or mistyped value counts as production, so a forgotten setting fails closed |
| `DEMO_MODE` | off | Turns on the open sign-in and "Reset demo". On for the public demo and locally (`.env.example`); off for a real deployment |
| `JWT_SECRET` | a development-only value | **Required in production**: the app refuses to start with the default or with fewer than 32 characters. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `TOKEN_TTL_HOURS` | `8` | |

## Submissions API
| Endpoint | Who | What |
|---|---|---|
| `POST /api/submissions` | marketers, affiliates | Submit copy. Saves version 1, runs the pre-check and saves its flags, and logs the event, **in one transaction**. The partner comes from the role used, never from the request |
| `GET /api/submissions` | everyone | What this role may see, with open, accepted and total flag counts, "overdue", and `yours` (you submitted it or wrote a version, so you can't review it). Filters: `tab` (`needs_review`, `waiting`, `done`), `due` (`overdue`, `next_3_days`, `this_week`, `later`), `product`, `channel`, `affiliate_id`, `mine`, `updated` (reviewers: changed since the last version you acted on: a decision, a reopened flag or an internal note). Done is most recent first; everything else soonest launch first |
| `GET /api/submissions/counts` | everyone | How many match each tab with the same filters. **The list and the counts share one query**, so a number can never disagree with the list it links to |
| `GET /api/affiliates` | everyone | The partners this role may filter by: all for reviewers, your own for an affiliate, none for marketers |
| `GET /api/insights/recurring-issues?days=30` | reviewers | Issues reviewers **confirmed** in the period (1–365 days), by rule and by partner, top 5 each; `total` counts all of them, internal submissions included. An issue and its carried-over copies on later versions count once, by the latest decision: reopened or dismissed on a later version, it drops out; confirmed and then fixed, it still counts; re-confirmed, it's dated by the re-confirmation. This is what compliance uses to coach a team or partner that keeps making the same mistake |
| `GET /api/submissions/{id}` | anyone who may see it | Current copy, its flags, versions, history, and **allowed actions with reasons** |

- **Who sees what:** reviewers see everything; marketers see internal work; an affiliate sees only their partner's submissions. Anything else is a **404, the same as a missing id**, so ids can't be probed.
- **Submitters see the pre-check flags right away**, so they can fix "5.99%" before a reviewer opens it. Affiliates don't see internal notes or why a reviewer dismissed a flag.
- **Allowed actions come from the server** (`app/permissions.py`), e.g. `"approve": {"allowed": false, "reason": "2 flags still open."}` or `"You can't review your own work."`. The screens only display them; the endpoints that act enforce the same functions.
- **Bad input is a 422** with a readable `detail`, a `code` (`title_blank`, `copy_blank`, `launch_date_past`, `invalid_input`) and, for field errors, the field name. The copy is stored exactly as written, because highlights point at character positions in it.
- **Dates** ("today", "overdue") are in Pacific time, not the server's clock.

## Review decisions
The screens say **"Confirm issue"** and **"Not an issue"**; the API keeps `accept` and `dismiss`. ("Accept" read as "this copy is acceptable", the opposite of what it meant.)

| Endpoint | What |
|---|---|
| `POST /api/flags/{id}/decision` | `accept` (shown as "Confirm issue"), `dismiss` ("Not an issue", a reason is required) or `reopen` one flag. One call per flag, so the screen autosaves; repeating a decision changes nothing and isn't logged twice |
| `POST /api/submissions/{id}/decision` | `approve`, `request_changes` or `reject`, with an optional shared note (the submitter sees it) and internal note (staff only) |

- **Approve needs every flag marked "not an issue".** A confirmed issue (`accepted`) is a problem to fix, so the reviewer requests changes instead (409 `flags_open` / `flags_accepted`). Zero flags still needs a person to approve.
- **Request changes** needs a confirmed issue or a shared note, so the submitter knows what to fix; **reject** needs a shared note with the reason. Rejected is final.
- **Every decision is checked on the server:** reviewer role (403 `wrong_role`), not your own work, by person (403 `own_work`), still in review (409 `not_in_review`), and the version you're looking at is still current (409 `stale_version`, "updated to v2, reload").
- **The submission row is locked during a decision,** so two reviewers can't decide on a stale view at once, and the audit events are written in the same transaction.
- **What submitters see:** confirmed issues, decisions and shared notes. Flags marked "not an issue" show as such; the reason and internal notes stay internal (hidden from affiliates).

## Versions: fix and resubmit
`POST /api/submissions/{id}/versions` with `{copy_text, expected_version_no}`: the submitter, in the role they submitted with, saves a new version of the copy. Only the copy changes; title, product, channel and launch date stay (a different piece is a new submission).

| Status before | After | Logged as |
|---|---|---|
| In review | stays in review | updated during review |
| Changes requested | back in review | resubmitted |
| Approved | back in review; the approval stays recorded on the version it was given for | resubmitted |
| Rejected | refused (409 `final`): start a new submission from this copy | |

- **Refused:** the same copy again, ignoring spacing (409 `identical_copy`); an outdated view, when a newer version was saved meanwhile (409 `stale_version`); blank copy (422).
- **One transaction:** lock the submission, save the version (versions are never edited), run the pre-check, carry over decisions, log the event.
- **Carry-over:** a decided flag on the previous version keeps its decision (who, when, why) when the same rule flags the same words **at the place those words moved to**. The old and new copy are compared character by character, so a decision follows its own occurrence (deleting the first "5.99%" never hands its decision to the second), and words that changed even partly get a fresh flag. It's marked "carried over" and can be reopened. A confirmed issue on unchanged words stays confirmed, so it still blocks approval.
- **"What changed":** the detail includes `baseline`, the copy of the version to compare with. For a reviewer, that's the last version they acted on (a decision, a reopened flag or an internal note); for the submitter, the version the last review decision was made on. It's empty when there's nothing older to compare. The queue marks rows that are `updated_since_you_reviewed`.

## Sample data
`python -m app.seed` (and "Reset demo") loads 7 people in 9 roles and **13 submissions with their history**, so every screen has something to show. Each submission is played through the same code the API uses: submitted, flags decided, changes requested, resubmitted, approved or rejected (`backend/app/sample_stories.py`). So the flags come from the real rules, decisions carry over for real, and the history is the real audit trail. Dates are relative to today, so there's always something overdue and something launching soon.

| Who | Submissions | Shows |
|---|---|---|
| Priya (marketer) | Spring email (in review), balance transfer email (waiting on her changes), rate check page (approved first time, one flag dismissed with a reason) | A marketer's whole week |
| Jordan (marketer and reviewer) | Rewards card post (nothing flagged, still needs a person), homebuyer blog post (waiting on Jordan, launched yesterday: overdue) | Nobody reviews their own work: Alex reviews Jordan's |
| Sam (LendFinder) | Landing page with many flags (launches tomorrow), $199/month ad (waiting on changes) | "Launching in 3 days, not approved", split by who it's waiting on |
| Sam (RateScout) | Rates post: sent back by Alex, fixed, approved | Same person, other partner: different lists |
| Taylor (CardCompare) | Comparison page: sent back, **resubmitted yesterday**; holiday email from three weeks ago (approved) | "Updated since you reviewed", what changed, a carried-over dismissal |
| Morgan (HomeQualify) | Display ad (launched 2 days ago, not reviewed: overdue); "you've been approved" email (**rejected**) and its restart | Overdue, final decisions, starting again |

Recurring issues then show 12 confirmed issues in the last 30 days, led by missing advertising disclosures, with CardCompare as the partner to coach first.

To date the history, each step's rows are moved back after it runs. The versions and the audit trail refuse updates, so the seed lifts those two blocks for its own update and restores them in the same transaction; the app itself never edits history. The backend tests use only the first three submissions, just submitted, so they stay small and fixed.

## Data model
Seven tables: `affiliate`, `app_user`, `membership` (a person can hold several roles, e.g. marketer and reviewer, or affiliate at two partners), `submission`, `submission_version`, `flag` and `review_event` (the audit trail).

Rules that must never break are enforced by the database itself, not only by application code:
- an affiliate membership always names its affiliate, and other roles never do
- a dismissed flag always has a reason (whitespace doesn't count); a flag highlights a range **inside its version's copy, and its matched text is exactly that slice**, or no range at all (a whole-copy flag)
- **versions are never edited** (flags point at character positions in a fixed text) and **the audit trail is append-only**: both are enforced by database triggers

## Pre-check rules
Before a reviewer opens a piece, the server checks its copy against ClearPath's rules (`backend/app/rules/`). Each finding is saved as a flag on the exact words, with an explanation and a suggested fix, in the same transaction as the submission. A person still decides every flag. These are **illustrative examples, not legal advice**: in real life compliance owns the list.

| Rule | Catches | Applies to |
|---|---|---|
| `NO_GUARANTEE` | "guaranteed approval", "everyone gets approved" | all |
| `NO_CREDIT_CHECK` | "no credit check" | all products |
| `PREAPPROVED_VS_PREQUAL` | "pre-approved" (implies a firm offer) | mortgage, cards |
| `RATE_NEEDS_APR` | a rate with no "APR" in the same sentence | all products |
| `PAYMENT_TRIGGER` | "$199/month", "36 months", "$0 down" without the APR in the same sentence | personal loans |
| `URGENCY_NO_DATE` | "act now", "limited time" with no end date in the same sentence | all |
| `AFFILIATE_DISCLOSURE` | no "advertising partner" / "paid advertisement" line (whole copy) | affiliate submissions |
| `MISSING_DISCLOSURE` | the product's required line is absent (whole copy) | per product |

- **Dodges are cleaned up before matching:** zero-width and other invisible characters, non-breaking spaces, curly quotes, and hyphens slipped into words. Highlights are mapped back, so they land on the characters that were actually written.
- **Whole words only** ("APR" isn't "April"), and the same words get at most one flag per rule.
- **Known limits:** patterns miss rewording. The rules lean toward over-flagging, because a false flag costs one click and a miss costs a violation.
