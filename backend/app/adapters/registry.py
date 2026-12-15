"""All available adapters. Add a new retailer-specific adapter here."""
from app.adapters.base import AdapterInfo, RetailerAdapter
from app.adapters.structured_data import StructuredDataAdapter
from app.scanners.http import PoliteClient

ADAPTERS: dict[str, type[RetailerAdapter]] = {
    StructuredDataAdapter.info.key: StructuredDataAdapter,
}


def list_adapters() -> list[AdapterInfo]:
    return [cls.info for cls in ADAPTERS.values()]


def build_adapter(key: str, client: PoliteClient) -> RetailerAdapter | None:
    cls = ADAPTERS.get(key)
    return cls(client) if cls else None
