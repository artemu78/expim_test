from datetime import date

from pydantic import BaseModel, ConfigDict

from ..catalog import Name
from ..inventory import Money, Quantity


class MockLine(BaseModel):
    model_config = ConfigDict(extra='forbid')
    external_product_id: Name
    quantity: Quantity
    unit_price_kopecks: Money
    commission_kopecks: Money = 0
    logistics_kopecks: Money = 0
    advertising_kopecks: Money = 0


class MockSale(BaseModel):
    source_date: date
    warehouse_id: Quantity
    line: MockLine
