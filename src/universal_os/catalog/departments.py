"""Numbered department directory, separate from module entitlements.

A department can reuse a shared workspace without implying that its dedicated
business workflow is implemented or that the current user can execute it.
"""
from dataclasses import dataclass

from universal_os.catalog.modules import ModuleRegistry, ModuleStatus, module_registry


@dataclass(frozen=True, slots=True)
class Department:
    department_id: str
    name: str
    workspace_id: str | None


DEPARTMENTS = (
    Department("D01", "Administration and management", "workspace.business"),
    Department("D02", "Human resources", "workspace.business"),
    Department("D03", "Finance and accounting", "workspace.finance"),
    Department("D04", "Sales and CRM", "workspace.business"),
    Department("D05", "Procurement", "workspace.business"),
    Department("D06", "Inventory and logistics", "workspace.manufacturing"),
    Department("D07", "Project and operations", "workspace.business"),
    Department("D08", "Software engineering", "workspace.developer"),
    Department("D09", "Cybersecurity and DFIR", "workspace.cybersecurity"),
    Department("D10", "DevSecOps and IT", "workspace.devsecops"),
    Department("D11", "Quality assurance", "workspace.developer"),
    Department("D12", "Customer support", "workspace.business"),
    Department("D13", "Marketing and content", "workspace.business"),
    Department("D14", "Legal and compliance", "workspace.legal"),
    Department("D15", "Education", "workspace.education"),
    Department("D16", "Healthcare", "workspace.healthcare"),
    Department("D17", "Engineering and fabrication", "workspace.engineering"),
    Department("D18", "Manufacturing", "workspace.manufacturing"),
    Department("D19", "Retail and e-commerce", "workspace.retail"),
    Department("D20", "Freelancer and creator", "workspace.freelancer"),
    Department("D21", "Personal workspace", "workspace.personal"),
    Department("D22", "Research and development", None),
    Department("D23", "Agriculture", "workspace.agriculture"),
    Department("D24", "Fleet and transport", None),
    Department("D25", "Facilities and maintenance", "workspace.engineering"),
)


def department_directory(
    enabled_module_ids: set[str],
    registry: ModuleRegistry = module_registry,
) -> list[dict]:
    """Describe shared workspace access; never confer operation permissions."""
    result = []
    for department in DEPARTMENTS:
        workspace = None
        if department.workspace_id is not None:
            module = registry.get(department.workspace_id)
            workspace = {
                "module_id": module.module_id,
                "name": module.name,
                "status": module.status.value,
                "enabled": (
                    module.status == ModuleStatus.AVAILABLE
                    and module.module_id in enabled_module_ids
                ),
            }
        result.append({
            "department_id": department.department_id,
            "name": department.name,
            "domain_workflow_status": "planned",
            "shared_workspace": workspace,
        })
    return result
