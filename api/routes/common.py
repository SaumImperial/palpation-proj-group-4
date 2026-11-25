from fastapi import Request

from ..store import Store


def store_of(request: Request) -> Store:
    return request.app.state.store
