# Shift planning and attendance corrections — development preview

HR D02 manage creates one advisory shift per employee/day, with site code, day/night label and planned minutes. D02 read lists rosters; D02 manage edits a roster using its expected version. Roster entries do not change existing supervisor assignments, offline sync, actual attendance or payroll automatically.

Approved attendance records receive a version initialized to 1. HR can submit a correction containing attendance ID, unique reference, proposed minutes, reason and current version. Only one request can be pending per attendance record. Submission increments its version but does not change actual minutes. D02 approve reviews with a note; the original attendance submitter and correction requester cannot decide. Approval updates minutes and revision in the same transaction as the decision and audit; rejection preserves previous minutes. Original and proposed counts remain in correction history. No correction changes employee, site, date, evidence, sync receipt or payroll drafts.

API: GET/POST /api/v1/business/shift-rosters; PATCH /shift-rosters/{id}; GET/POST /attendance-corrections; POST /attendance-corrections/{id}/decision under the business prefix. D02 web screens expose these operations. Migration 0021 follows 0020.

Limitations: one shift per day, no actual clock-in/out, overlap or overtime computation, mandatory roster checks, statutory payroll, site-restricted HR, correction of rejected attendance, or production deployment. Test with synthetic data. CI, independent review, migration/restore validation and client acceptance required before release.
