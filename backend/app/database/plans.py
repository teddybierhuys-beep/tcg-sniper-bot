"""Reads and writes a business's own targets for a product (ProductPlan) through the Product object.

product.target_price_cents = 4999 stores the price for the business the session is scoped to; another
business reading the same (shared) product sees its own value, or None. All plans of a business are
read in one query and kept until the next commit or rollback, so a list of products stays fast."""
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session, object_session

KEY = "product_plans"


def _plans(session: Session, workspace_id: int) -> dict:
    from app.models import ProductPlan
    loaded = session.info.setdefault(KEY, {})
    if workspace_id not in loaded:
        with session.no_autoflush:
            plans = {p.product_id: p for p in session.scalars(
                select(ProductPlan).where(ProductPlan.workspace_id == workspace_id))}
        # Not in the database yet, but already set in this session
        plans.update({p.product_id: p for p in session.new
                      if isinstance(p, ProductPlan) and p.workspace_id == workspace_id})
        loaded[workspace_id] = plans
    return loaded[workspace_id]


def _saved_in(product) -> Session | None:
    """The session, once the product has a row in the database."""
    state = inspect(product)
    return object_session(product) if state.persistent else None


def read(product, field: str):
    draft = product.__dict__.get("_plan_draft")
    if draft and field in draft:
        return draft[field]
    session = _saved_in(product)
    workspace_id = session.info.get("workspace_id") if session is not None else None
    plan = _plans(session, workspace_id).get(product.id) if workspace_id is not None else None
    return getattr(plan, field) if plan is not None else None


def write(product, field: str, value) -> None:
    session = _saved_in(product)
    if session is None:   # a new product: stored together with it (see store_drafts)
        product.__dict__.setdefault("_plan_draft", {})[field] = value
        return
    from app.database.tenancy import TenancyError
    from app.models import ProductPlan
    workspace_id = session.info.get("workspace_id")
    if workspace_id is None:
        raise TenancyError("Product targets belong to a business: scope the session first")
    plans = _plans(session, workspace_id)
    plan = plans.get(product.id)
    if plan is None:
        if value is None:
            return
        plan = plans[product.id] = ProductPlan(product_id=product.id, workspace_id=workspace_id)
        session.add(plan)
    setattr(plan, field, value)


@event.listens_for(Session, "after_flush")
def store_drafts(session: Session, _ctx) -> None:
    """New products just got their id: store the targets that were set on them."""
    from app.models import Product, ProductPlan
    for obj in list(session.new):
        if not isinstance(obj, Product):
            continue
        draft = {k: v for k, v in (obj.__dict__.pop("_plan_draft", None) or {}).items() if v is not None}
        if not draft:
            continue
        from app.database.tenancy import TenancyError
        workspace_id = session.info.get("workspace_id") or obj.workspace_id
        if workspace_id is None:
            raise TenancyError("Product targets belong to a business: scope the session first")
        plan = ProductPlan(product_id=obj.id, workspace_id=workspace_id, **draft)
        session.add(plan)   # written by the flush that commit() repeats until nothing is left
        if workspace_id in session.info.get(KEY, {}):
            session.info[KEY][workspace_id][obj.id] = plan


@event.listens_for(Session, "after_commit")
@event.listens_for(Session, "after_soft_rollback")
def forget(session: Session, *_args) -> None:
    session.info.pop(KEY, None)
