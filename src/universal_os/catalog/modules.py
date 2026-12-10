"""Canonical workspace module catalog.

Catalog entries describe platform capabilities; a catalog entry does not mean
that its full profession-specific workflow is already implemented.
"""
from dataclasses import asdict, dataclass
from enum import StrEnum

from universal_os.core.errors import ResourceNotFound


class ModuleStatus(StrEnum):
    AVAILABLE = "available"
    PLANNED = "planned"


@dataclass(frozen=True, slots=True)
class WorkspaceModule:
    module_id: str
    name: str
    category: str
    description: str
    status: ModuleStatus
    version: str = "0.1.0"


_MODULES = (
    WorkspaceModule("workspace.developer", "Developer Workspace", "technology", "Development projects, repositories, APIs and delivery workflows.", ModuleStatus.AVAILABLE),
    WorkspaceModule("workspace.cybersecurity", "Cybersecurity Workspace", "security", "Security research, vulnerability management and defensive operations.", ModuleStatus.AVAILABLE),
    WorkspaceModule("workspace.devsecops", "DevSecOps Workspace", "security", "Secure CI/CD, code scanning, dependency and release controls.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.engineering", "Engineering Workspace", "engineering", "Engineering projects, assets, maintenance and technical records.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.healthcare", "Healthcare Workspace", "healthcare", "Clinic administration and healthcare operations; clinical use requires separate compliance validation.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.education", "Education Workspace", "education", "Learning management, classes, assignments and institutional operations.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.business", "Business Workspace", "business", "Organization, customers, projects, approvals and operations.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.finance", "Finance Workspace", "business", "Budgets, invoices, expenses and financial reporting.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.retail", "Retail Workspace", "commerce", "Catalog, orders, inventory and retail operations.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.manufacturing", "Manufacturing Workspace", "industry", "Production planning, quality, maintenance and shop-floor operations.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.legal", "Legal Workspace", "professional", "Matter tracking, document workflows and legal operations.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.agriculture", "Agriculture Workspace", "industry", "Farm operations, crop planning and resource tracking.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.freelancer", "Freelancer Workspace", "professional", "Client work, proposals, tasks, time and invoices.", ModuleStatus.PLANNED),
    WorkspaceModule("workspace.personal", "Personal Workspace", "personal", "Personal projects, tasks, files and planning.", ModuleStatus.PLANNED),
)


class ModuleRegistry:
    def __init__(self, modules: tuple[WorkspaceModule, ...] = _MODULES) -> None:
        identifiers = [module.module_id for module in modules]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Module identifiers must be unique.")
        self._modules = {module.module_id: module for module in modules}

    def list(self, *, category: str | None = None) -> list[WorkspaceModule]:
        values = self._modules.values()
        if category:
            values = (item for item in values if item.category == category)
        return sorted(values, key=lambda item: item.module_id)

    def get(self, module_id: str) -> WorkspaceModule:
        module = self._modules.get(module_id)
        if module is None:
            raise ResourceNotFound("Workspace module")
        return module

    @staticmethod
    def serialize(module: WorkspaceModule) -> dict:
        result = asdict(module)
        result["status"] = module.status.value
        return result


module_registry = ModuleRegistry()
