"""Shared request dependencies and parameter parsing for the API routers."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def parse_country(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    value = value.strip().upper()
    if len(value) != 2 or not value.isalpha():
        raise HTTPException(422, "country must be a 2-letter ISO code, e.g. GB")
    return value
