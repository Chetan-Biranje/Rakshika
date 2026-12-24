"""Allowlisted notification events; never copy audit metadata into the outbox."""
from universal_os.catalog.department_work import department_access
from universal_os.core.site_scope import has_all_sites
from universal_os.models import IntegrationEvent

EVENT_DEPARTMENTS = {
    "fabrication.order.submit": ("D17",),
    "fabrication.order.decision": ("D17",),
    "fabrication.order.start": ("D17",),
    "fabrication.order.progress": ("D17",),
    "fabrication.card.create": ("D17",),
    "fabrication.card.start": ("D17",),
    "fabrication.card.progress": ("D17",),
    "fabrication.material.issue": ("D17", "D06"),
    "fabrication.material.return": ("D17", "D06"),
    "fabrication.quality.submit": ("D17", "D11"),
    "fabrication.quality.decision": ("D17", "D11"),
    "fabrication.report.submit": ("D17",),
    "fabrication.report.decision": ("D17",),
    "attendance.sync.submit": ("D02",),
    "attendance.correction.submit": ("D02",),
    "attendance.correction.decision": ("D02",),
    "attendance.roster.change": ("D02",),
}


def enqueue_notification(session, user, action):
    if action in EVENT_DEPARTMENTS:
        session.add(IntegrationEvent(tenant_id=user.tenant_id, action=action))


def visible_actions(user):
    return tuple(action for action, departments in EVENT_DEPARTMENTS.items()
                 if all(department_access(user, department)["read"] for department in departments)
                 and ("D17" not in departments or has_all_sites(user)))
