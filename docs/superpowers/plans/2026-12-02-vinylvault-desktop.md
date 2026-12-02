# VinylVault Desktop Implementation Plan

> Use writing-plans for the plan, executing-plans for integration, subagent-driven-development for feature work, and code-review for the final review.

**Goal:** Build the Russian Windows desktop client against the existing VinylVault database.

**Architecture:** Tkinter pages use parameterized PostgreSQL queries through a worker and a shared UI toolkit. Sales, returns, deliveries and repricing use the database procedures. Application roles are installed separately.

**Tech Stack:** Python 3.11+, Tkinter/ttk, psycopg 3, PostgreSQL.

**Spec:** Desktop implementation request, `database/README.md`, current SQL scripts and `design/mockups/README.md`.

## Global Constraints

- Launch from the project root with `python -m vinylvault` and standard PG environment variables.
- Match the eight approved PNG layouts in the milk and berry palette.
- Use numeric IDs for selection, Decimal for previews, and Asia/Vladivostok for dates.
- Keep writes atomic, keep drafts on failure, and report uncertain commits before retries.
- Bootstrap schema and seed only when creating the separate training database.

## Review Focus

- Distinguish blank and explicit zero discounts after persistence.
- Return a sale item exactly once, including when a physical copy is sold again.
- Roll back early delivery batches and reference entities when a later batch fails.
- Check stored receipt totals after stock repricing.
- Check effective permissions including implicit PUBLIC procedure execution.

### Task 1 — Connection, shell, catalog

- [x] Add `db.py`, `ui.py`, `app.py`, `catalog.py` and the module entry point.
- [x] Verify 4 seed editions, 3 available copies, filters and catalog layout at 1366×768.

### Task 2 — Sales and returns

- [x] Add `sales.py` with the sale draft, receipt history and return by sale-item ID.
- [x] Verify anonymous, default and explicit-zero discounts, repeated return rejection, stock refresh and both sale screen layouts.

### Task 3 — Receiving

- [x] Add `delivery.py` with a reusable edition form, transaction function, draft and delivery history.
- [x] Verify several batches share the document ID, a rejected second batch rolls back all inserts, and cancellation leaves no records.

### Task 4 — Management and permissions

- [x] Add customers, references, reports and audit pages, plus `database/roles.sql` and `database/audit_access.sql`.
- [x] Verify seed report 3900 / 900 / 3000, customer history, role enforcement and management layouts.
- [x] Document PowerShell setup and review the changes against baseline 6a9df3b.

