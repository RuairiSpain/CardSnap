"""Tenant-scoped repository: every query is filtered by club_id and inserts are stamped with it (ADR-0005)."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.db.base import Base

T = TypeVar("T", bound=Base)


class TenantRepository(Generic[T]):
    def __init__(self, session: Session, club_id: uuid.UUID, model: type[T]) -> None:
        self.session = session
        self.club_id = club_id
        self.model = model
        table = model.__table__
        self._club_col: sa.ColumnElement[Any] = table.c.club_id
        self._id_col: sa.ColumnElement[Any] = table.c.id

    def select(self) -> sa.Select[tuple[T]]:
        return sa.select(self.model).where(self._club_col == self.club_id)

    def where(self, *criteria: sa.ColumnElement[bool]) -> sa.Select[tuple[T]]:
        return self.select().where(*criteria)

    def get(self, entity_id: uuid.UUID | None) -> T | None:
        if entity_id is None:
            return None
        return self.session.scalars(self.where(self._id_col == entity_id)).first()

    def require(self, entity_id: uuid.UUID | None, resource: str) -> T:
        entity = self.get(entity_id)
        if entity is None:
            raise not_found(resource)
        return entity

    def require_code(self, entity_id: uuid.UUID | None, code: str) -> T:
        entity = self.get(entity_id)
        if entity is None:
            raise AppError(code)
        return entity

    def first(self, *criteria: sa.ColumnElement[bool]) -> T | None:
        return self.session.scalars(self.where(*criteria)).first()

    def list(self, *criteria: sa.ColumnElement[bool], order_by: Sequence[Any] = ()) -> list[T]:
        stmt = self.where(*criteria)
        if order_by:
            stmt = stmt.order_by(*order_by)
        return list(self.session.scalars(stmt))

    def count(self, *criteria: sa.ColumnElement[bool]) -> int:
        stmt = sa.select(sa.func.count()).select_from(self.model).where(self._club_col == self.club_id, *criteria)
        return int(self.session.execute(stmt).scalar_one())

    def group_count(self, column: sa.ColumnElement[Any], *criteria: sa.ColumnElement[bool]) -> dict[Any, int]:
        stmt = (
            sa.select(column, sa.func.count())
            .select_from(self.model)
            .where(self._club_col == self.club_id, *criteria)
            .group_by(column)
        )
        return {key: int(n) for key, n in self.session.execute(stmt).all()}

    def sum(self, column: sa.ColumnElement[Any], *criteria: sa.ColumnElement[bool]) -> int:
        stmt = sa.select(sa.func.coalesce(sa.func.sum(column), 0)).select_from(self.model).where(
            self._club_col == self.club_id, *criteria
        )
        return int(self.session.execute(stmt).scalar_one())

    def add(self, entity: T) -> T:
        entity.club_id = self.club_id  # type: ignore[attr-defined]
        self.session.add(entity)
        return entity

    def delete(self, entity: T) -> None:
        self.session.delete(entity)

    def delete_where(self, *criteria: sa.ColumnElement[bool]) -> int:
        stmt = sa.delete(self.model).where(self._club_col == self.club_id, *criteria)
        return int(self.session.execute(stmt).rowcount)

    def update_where(self, values: dict[str, Any], *criteria: sa.ColumnElement[bool]) -> int:
        stmt = sa.update(self.model).where(self._club_col == self.club_id, *criteria).values(**values)
        return int(self.session.execute(stmt).rowcount)
