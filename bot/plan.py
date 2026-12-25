"""The typed plan. A planner may only produce this; it never writes SQL or facts."""
from typing import Literal

from pydantic import BaseModel, Field

Op = Literal["lookup", "list", "details", "rank", "count", "sum", "avg", "difference", "text", "smalltalk", "clarify", "handoff"]


class Filter(BaseModel):
    column: str = Field(description="table.column")
    op: Literal["in", "not_in", "eq", "lt", "lte", "gt", "gte", "between", "is"] = "in"
    values: list = Field(default_factory=list, description="stored values, or numbers / ISO dates for comparisons")
    said: str = Field("", description="the customer's words this came from")


class Link(BaseModel):
    """One piece of the message and what it was tied to."""
    said: str
    role: Literal["condition", "asked", "operation", "table", "small talk", "missing", "text"]
    to: str = ""


class Plan(BaseModel):
    op: Op = "list"
    entity: str | None = Field(None, description="table whose rows are listed, ranked or counted")
    asks: list[str] = Field(default_factory=list, description="table.column values to report")
    filters: list[Filter] = Field(default_factory=list)
    order_by: str | None = None
    descending: bool = False
    limit: int = 1
    position: int = Field(1, description="2 for 'second cheapest'")
    times: int = Field(1, description="how many of the item, for 'price of 3 ...'")
    group_by: str | None = Field(None, description="table to group by, for questions like 'which store has the most stock'")
    text_row: list[str] | None = Field(None, description="[table, topic] of a policy row to quote")
    missing: list[str] = Field(default_factory=list)
    unsupported: bool = Field(False, description="asks about a service no table, column or policy speaks of, so no planner may answer it")
    reason: str = ""
    links: list[Link] = Field(default_factory=list)
    note: str = ""
    planner: str = "rules"
