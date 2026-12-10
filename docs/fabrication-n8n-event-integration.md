# Fabrication n8n integration contract — development preview

The existing n8n workflow Universal Fabrication Business Automatic (ID 4Wyj02OMsLjwyafw, inspected version 222cc62c-675a-44c6-98ff-340cff45435f) has 60 nodes and one reported active trigger. It runs synthetic pilot paths; no live event receiver was identified. Preserve the published workflow, credentials and synthetic records. Do not create another workflow or publish modifications before isolated acceptance.

Migration 0022 adds a transactional notification outbox. Allowlisted domain audit calls enqueue minimal action-only events in the same transaction as the actual domain write. No historical backfill, employee ID, resource ID, business record, attendance minutes, financial amount, message, photo, location, or audit metadata is exported. Events cover fabrication orders, job cards, material movements, quality reviews, daily reports, supervisor attendance sync and correction/roster events. They are notifications that a record changed, not executable business approvals or actual stock threshold alerts.

## Consumer API
Use an authorized access token for a dedicated tenant identity with integrations:events:consume and only necessary department read permissions. Do not use administrator credentials. A cross-department event requires both relevant department reads. Store credentials in n8n credential storage, never node code, logs, source, or a query string.

1. POST /api/v1/integrations/events/claim. Returns event:null when none claimable or a competing claim wins; otherwise id, action, created_at, attempt, lease_id and lease_seconds (120).
2. Route the allowed action to a draft notification. Deduplicate using the stable event ID in a durable receiver-side store. Do not use lease_id as an event identity. No automatic approval, payment or message sending.
3. POST /api/v1/integrations/events/{id}/ack with {"lease_id":"the current lease UUID"} only after a durable, approved handling result. Repeating the same acknowledged lease is safe. An expired or replaced lease cannot be acknowledged.
4. Expired leases can be reclaimed up to five attempts; GET /api/v1/integrations/events/blocked-count reports exhausted items. No automated reset, deletion or replay of blocked events.

## Integration acceptance
Use existing workflow's draft/pilot path only after deployment and scoped authentication are configured. Test empty queue, duplicate delivery, crash after handling before ack, lease expiration, denied action, tenant isolation, retry ceiling and actual delivery receipts. A durable deduplication/notification store, expiry-aware credential provisioning, monitored schedule, approved destinations, retention policy, rate limits, production load testing and a recovery procedure are still required. The API offers at-least-once delivery, not exactly-once external delivery. The receiver must implement idempotency. No polling worker or live n8n connector is activated by this change. No user data transmitted, no paid API use, no webhook registered or workflow edited.

Use synthetic records until CI and independent review. Do not expose development endpoints publicly or bind a real tenant until approved.
