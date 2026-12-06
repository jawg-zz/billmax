"""Dialect-agnostic schema introspection helpers for idempotent migrations."""

from sqlalchemy import inspect


def has_table(bind, name: str) -> bool:
    return inspect(bind).has_table(name)


def has_column(bind, table: str, column: str) -> bool:
    inspector = inspect(bind)
    if not inspector.has_table(table):
        return False
    return any(col["name"] == column for col in inspector.get_columns(table))


def has_index(bind, table: str, index: str) -> bool:
    inspector = inspect(bind)
    if not inspector.has_table(table):
        return False
    return any(idx["name"] == index for idx in inspector.get_indexes(table))


def has_constraint(bind, table: str, name: str, type_: str | None = None) -> bool:
    inspector = inspect(bind)
    if not inspector.has_table(table):
        return False

    def _named(items):
        return any(item.get("name") == name for item in items)

    if type_ in (None, "foreignkey"):
        if _named(inspector.get_foreign_keys(table)):
            return True
    if type_ in (None, "unique"):
        if _named(inspector.get_unique_constraints(table)):
            return True
    if type_ in (None, "check"):
        if _named(inspector.get_check_constraints(table)):
            return True
    if type_ in (None, "primary"):
        pk = inspector.get_pk_constraint(table) or {}
        if pk.get("name") == name:
            return True
    return False
