"""Keeps every business's data separate.

How it works: after login, the request's database session is "scoped" to the person's workspace
(session.info["workspace_id"]). From then on, every query on a TenantScoped table automatically
gets "AND workspace_id = <that workspace>" added, also for joins, relationship loads, bulk updates
and bulk deletes. New rows are stamped with the workspace, and writing into another workspace's
rows raises an error instead of happening silently.

Background jobs run unscoped (they see everything) and scope themselves per workspace where they
work on one business's data (see scoped()).
"""
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.models.workspace import TenantScoped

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
                                 include_aliases=True, propagate_to_loaders=True))


@event.listens_for(Session, "before_flush")
def _stamp_workspace(session: Session, _ctx, _instances) -> None:
    wid = session.info.get(KEY)
    for obj in session.new:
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
            if isinstance(obj, TenantScoped) and obj.workspace_id not in (None, wid):
                raise TenancyError(f"{type(obj).__name__} belongs to another workspace")
