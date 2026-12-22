"""Keeps every business's data separate.

How it works: after login, the request's database session is "scoped" to the person's workspace
(session.info["workspace_id"]). From then on, every query on a TenantScoped table automatically
gets "AND workspace_id = <that workspace>" added, also for joins, relationship loads, bulk updates
and bulk deletes. New rows are stamped with the workspace, and writing into another workspace's
rows raises an error instead of happening silently.

SharedOrOwn tables (catalogue and observations) hold shared rows (workspace_id NULL) next to rows of
one business: queries then return the shared rows plus the business's own. What a customer adds is
stamped with their workspace; what the app owner adds is shared.

Background jobs run unscoped (they see everything) and scope themselves per workspace where they
work on one business's data (see scoped()).
"""
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event, or_, select, true
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.models.workspace import SharedOrOwn, TenantScoped, Workspace

KEY = "workspace_id"


class TenancyError(RuntimeError):
    pass


def current_workspace(db: Session) -> int | None:
    return db.info.get(KEY)


def set_workspace(db: Session, workspace_id: int | None) -> None:
    if workspace_id is None:
        db.info.pop(KEY, None)
    else:
        db.info[KEY] = workspace_id


@contextmanager
def scoped(db: Session, workspace_id: int | None) -> Iterator[Session]:
    """Temporarily scope a session to one workspace (None = unscoped)."""
    before = current_workspace(db)
    set_workspace(db, workspace_id)
    try:
        yield db
    finally:
        set_workspace(db, before)


@event.listens_for(Session, "do_orm_execute")
def _add_workspace_filter(state: ORMExecuteState) -> None:
    wid = state.session.info.get(KEY)
    if wid is None or state.is_column_load:
        return
    if state.is_select or state.is_update or state.is_delete:
        state.statement = state.statement.options(
            with_loader_criteria(TenantScoped, lambda cls: cls.workspace_id == wid,
                                 include_aliases=True, propagate_to_loaders=True),
            with_loader_criteria(SharedOrOwn, lambda cls: or_(cls.workspace_id.is_(None), cls.workspace_id == wid),
                                 include_aliases=True, propagate_to_loaders=True))


def is_platform(session: Session, workspace_id: int) -> bool:
    known = session.info.setdefault("platform_workspaces", {})
    if workspace_id not in known:
        t = Workspace.__table__
        known[workspace_id] = bool(session.connection().execute(
            select(t.c.is_platform).where(t.c.id == workspace_id)).scalar())
    return known[workspace_id]


def sees_demo(session: Session) -> bool:
    """The made-up example data belongs to the app owner's own business. Customers never see it
    between their real products."""
    wid = current_workspace(session)
    return wid is None or is_platform(session, wid)


def without_demo(session: Session, model):
    """Condition for lists: leaves out the example data for customers."""
    return true() if sees_demo(session) else model.is_demo.is_(False)


@event.listens_for(Session, "before_flush")
def _stamp_workspace(session: Session, _ctx, _instances) -> None:
    wid = session.info.get(KEY)
    for obj in session.new:
        if isinstance(obj, SharedOrOwn) and wid is not None:
            if obj.workspace_id is None and not is_platform(session, wid):
                obj.workspace_id = wid
            elif obj.workspace_id not in (None, wid):
                raise TenancyError(f"{type(obj).__name__} belongs to another workspace")
        if not isinstance(obj, TenantScoped):
            continue
        if obj.workspace_id is None:
            if wid is None:
                raise TenancyError(f"{type(obj).__name__} created without a workspace")
            obj.workspace_id = wid
        elif wid is not None and obj.workspace_id != wid:
            raise TenancyError(f"{type(obj).__name__} belongs to another workspace")
    if wid is not None:
        for obj in list(session.dirty) + list(session.deleted):
            if isinstance(obj, (TenantScoped, SharedOrOwn)) and obj.workspace_id not in (None, wid):
                raise TenancyError(f"{type(obj).__name__} belongs to another workspace")
