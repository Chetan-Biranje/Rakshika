# Offline attendance proof suite and approved-attendance report — design note

Status: development preview. Synthetic data only. Not a release claim, not live worker data.

## Intent

A supervisor records attendance offline, the app replays it later, an office approver reviews it,
and the client receives a report built only from approved records. This change adds
(1) a PostgreSQL proof suite showing the existing sync, approval and correction logic keeps its
promises under retry and conflict, and (2) a report generator that reads only approved records.

No existing route, model or migration is changed. No new table. The report is computed on request.

## Properties proved (acceptance scenario: four-worker Wakad pilot, site `WAKAD`)

1. Retrying one offline event, sequentially or concurrently, creates exactly one attendance record,
   one receipt and one `attendance.sync.submit` audit row.
2. A conflicting submission returns HTTP 409, in two cases: the same `event_id` with different data,
   and a different `event_id` for an employee/day that already has a record. The stored record does
   not change. The conflict is resolved through the existing approve, then correction submit, then
   correction decision flow.
3. Every attendance approval, correction submission and correction decision leaves an audit row
   with the acting user and the affected record.
4. The report uses the effective approved record for each worker. Submitted, rejected and
   pending-correction state does not change it. Totals match an independent SQL calculation.
   The digest is reproducible for the same report data.

## Report

`GET /api/v1/attendance-reports/approved?site_code=&start_date=&end_date=` (D02 read, tenant scoped,
at most 93 days). Rows come only from `hr_attendance_records` with `status = 'approved'`. The
effective minutes are the record's current `minutes_worked`, which the correction workflow only
changes when a correction is approved. The response holds the report and a SHA-256 digest of its
canonical JSON (sorted keys, compact separators). Record `version` is excluded from the report on
purpose: submitting a correction increments it while the approved minutes stay the same.
Each report generation writes an `attendance.report.generate` audit row holding the digest.

## Approaches considered

- A: proof suite plus a read-only report, no schema change. Chosen by the owner.
- B: store generated reports in a table. Rejected for now: adds a migration on a branch where
  migrations 0008 and 0013 already need reconciliation.
- C: derive minutes from the correction ledger instead of the record. Used only as a test-side
  cross-check, not in production code, so the report and the oracle do not share logic.

## Non-goals and limits

- No clock-in/out, overtime, payroll, photos, GPS or biometrics.
- Not site-restricted HR access: D02 read is tenant-wide, as for existing attendance routes.
- The report does not list open corrections. It reports approved state only.
- Offline queueing in the browser is not exercised here. The tests cover the server contract.
- This does not establish a "first" claim. Other products offer offline attendance and approvals.
  The claim is narrower: these properties are tested and the report can be recomputed and checked.
