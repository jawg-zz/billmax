import uuid

from pydantic import BaseModel


class SearchResultItem(BaseModel):
    type: str
    id: uuid.UUID
    title: str
    subtitle: str
    path: str


class SearchResults(BaseModel):
    customers: list[SearchResultItem]
    invoices: list[SearchResultItem]
    subscriptions: list[SearchResultItem]
    cpe_devices: list[SearchResultItem]
    plans: list[SearchResultItem]
    tickets: list[SearchResultItem]
