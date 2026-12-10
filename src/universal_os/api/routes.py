"""Versioned public platform routes."""
from fastapi import APIRouter, HTTPException, Query, Request
from universal_os import __version__
from universal_os.catalog.registry import registry
from universal_os.config import get_settings
from universal_os.core.errors import ResourceNotFound

router = APIRouter()

@router.get("/platform", tags=["platform"])
def platform_info() -> dict:
    settings = get_settings()
    return {
        "name": settings.app_name, "version": __version__,
        "environment": settings.app_env, "api_version": "v1",
        "capabilities": ["product-catalog", "tenant-context", "rbac-policy",
                         "audit-contract", "database", "authentication"],
        "authentication": {"status": "local-database", "production_ready": False},
    }

@router.get("/products", tags=["products"])
def list_products(category: str | None = Query(default=None, min_length=1)) -> dict:
    products = registry.list(category=category)
    return {"items": [registry.serialize(product) for product in products], "count": len(products)}

@router.get("/products/{product_id}", tags=["products"])
def get_product(product_id: str) -> dict:
    try:
        product = registry.get(product_id)
    except ResourceNotFound as exc:
        raise HTTPException(status_code=404, detail={"code": exc.code, "message": exc.message}) from exc
    return registry.serialize(product)

@router.get("/request-context", tags=["platform"])
def request_context(request: Request) -> dict:
    return {"request_id": request.state.request_id}
