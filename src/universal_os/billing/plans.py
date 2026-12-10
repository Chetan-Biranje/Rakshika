"""CodeRaksha-approved Universal-OS subscription catalogue."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class Plan:
    plan_id: str
    name: str
    price_inr: int
    billing_period: str
    description: str
    features: tuple[str, ...]


PLANS = {
    "open_source": Plan("open_source", "Open Source", 0, "lifetime", "Community edition.", (
        "Core platform", "Community support", "Self-managed deployment",
    )),
    "premium": Plan("premium", "Premium", 1499, "year", "For individuals and small teams.", (
        "Premium workspace modules", "Standard integrations", "Priority support",
    )),
    "business": Plan("business", "Business", 4999, "year", "For growing organizations.", (
        "Business modules", "Organization roles", "Workflow automation", "Business support",
    )),
    "enterprise": Plan("enterprise", "Enterprise", 12499, "year", "For organizations with advanced administration needs.", (
        "Enterprise workspace modules", "Advanced access controls", "Audit and governance foundations",
        "Enterprise support",
    )),
}


def list_plans() -> list[dict]:
    return [
        {**asdict(plan), "features": list(plan.features)}
        for plan in PLANS.values()
    ]
