"""Initial department work categories, not specialized domain data schemas."""
from universal_os.catalog.departments import DEPARTMENTS

WORK_KINDS = {
    "D01": ("administrative_request", "policy_review"),
    "D02": ("onboarding_task", "training_task"),
    "D03": ("budget_review", "reconciliation_task"),
    "D04": ("sales_followup", "customer_request"),
    "D05": ("purchase_request", "supplier_review"),
    "D06": ("stock_review", "dispatch_task"),
    "D07": ("project_task", "operational_issue"),
    "D08": ("development_task", "release_review"),
    "D09": ("security_review", "incident_followup"),
    "D10": ("deployment_review", "maintenance_task"),
    "D11": ("test_task", "defect_review"),
    "D12": ("support_ticket", "service_review"),
    "D13": ("campaign_task", "content_review"),
    "D14": ("contract_review", "compliance_task"),
    "D15": ("course_planning", "assignment_review"),
    "D16": ("administrative_task", "facility_review"),
    "D17": ("site_task", "work_order_review"),
    "D18": ("production_task", "inspection_task"),
    "D19": ("catalog_review", "order_followup"),
    "D20": ("client_task", "deliverable_review"),
    "D21": ("personal_task", "planning_task"),
    "D22": ("experiment_task", "research_review"),
    "D23": ("farm_task", "resource_review"),
    "D24": ("vehicle_task", "dispatch_review"),
    "D25": ("maintenance_task", "inspection_task"),
}

if set(WORK_KINDS) != {item.department_id for item in DEPARTMENTS}:
    raise RuntimeError("Work categories must match the department directory.")


def department_access(user, department_id: str) -> dict[str, bool]:
    """Evaluate department permissions using only roles belonging to this tenant."""
    granted = {
        permission.key
        for role in user.roles
        if role.tenant_id == user.tenant_id
        for permission in role.permissions
    }
    admin = user.is_superuser or "*" in granted
    prefix = f"departments:{department_id}:"
    manage = admin or prefix + "manage" in granted
    approve = admin or prefix + "approve" in granted
    return {
        "read": manage or approve or prefix + "read" in granted,
        "manage": manage,
        "approve": approve,
    }
