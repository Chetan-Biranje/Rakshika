import pytest

from universal_os.catalog.registry import Product, ProductRegistry, ProductStatus
from universal_os.core.errors import ResourceNotFound


def test_registry_lists_products_in_stable_order():
    from universal_os.catalog.registry import registry

    products = registry.list()
    assert products
    assert [item.product_id for item in products] == sorted(item.product_id for item in products)


def test_registry_filters_category():
    from universal_os.catalog.registry import registry

    products = registry.list(category="cybersecurity")
    assert all(item.category == "cybersecurity" for item in products)


def test_unknown_product_returns_not_found():
    from universal_os.catalog.registry import registry

    with pytest.raises(ResourceNotFound):
        registry.get("does.not.exist")


def test_duplicate_product_ids_are_rejected():
    item = Product("same.id", "A", "x", "desc", ProductStatus.ACTIVE)
    with pytest.raises(ValueError):
        ProductRegistry((item, item))
