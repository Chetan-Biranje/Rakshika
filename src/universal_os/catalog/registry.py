"""Typed product registry with stable identifiers."""

from dataclasses import asdict, dataclass
from enum import StrEnum

from universal_os.core.errors import ResourceNotFound


class ProductStatus(StrEnum):
    ACTIVE = "active"
    PLANNED = "planned"
    DEPRECATED = "deprecated"


@dataclass(frozen=True, slots=True)
class Product:
    product_id: str
    name: str
    category: str
    description: str
    status: ProductStatus
    route: str | None = None


_PRODUCTS: tuple[Product, ...] = (
    Product(
        product_id="platform.command-center",
        name="Command Center",
        category="platform",
        description="Central administration and operational overview.",
        status=ProductStatus.ACTIVE,
        route="/command-center",
    ),
    Product(
        product_id="security.appsec",
        name="Application Security",
        category="cybersecurity",
        description="Application security workflows and research tools.",
        status=ProductStatus.PLANNED,
    ),
    Product(
        product_id="business.finance",
        name="Finance Management",
        category="business",
        description="Business finance, budgets and accounting workflows.",
        status=ProductStatus.PLANNED,
    ),
    Product(
        product_id="engineering.workspace",
        name="Engineering Workspace",
        category="engineering",
        description="Engineering projects, documentation and operations.",
        status=ProductStatus.PLANNED,
    ),
)


class ProductRegistry:
    def __init__(self, products: tuple[Product, ...] = _PRODUCTS) -> None:
        ids = [product.product_id for product in products]
        if len(ids) != len(set(ids)):
            raise ValueError("Product identifiers must be unique")
        self._products = {product.product_id: product for product in products}

    def list(self, *, category: str | None = None) -> list[Product]:
        products = self._products.values()
        if category:
            products = (product for product in products if product.category == category)
        return sorted(products, key=lambda product: product.product_id)

    def get(self, product_id: str) -> Product:
        product = self._products.get(product_id)
        if product is None:
            raise ResourceNotFound("Product")
        return product

    def serialize(self, product: Product) -> dict:
        result = asdict(product)
        result["status"] = product.status.value
        return result


registry = ProductRegistry()
