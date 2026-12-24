from datetime import date

from pydantic import BaseModel, ConfigDict

from ..catalog import Name
from ..inventory import Money, Quantity
from . import MockLine, MockSale


class WildberriesPayload(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sale_dt: date
    warehouse_id: Quantity
    nm_id: Name
    qty: Quantity
    retail_price_kopecks: Money
    acquiring_kopecks: Money = 0
    logistics_kopecks: Money = 0
    promotion_kopecks: Money = 0


def adapt(payload):
    item = WildberriesPayload.model_validate(payload)
    return MockSale(source_date=item.sale_dt, warehouse_id=item.warehouse_id,
        line=MockLine(external_product_id=item.nm_id, quantity=item.qty,
            unit_price_kopecks=item.retail_price_kopecks, commission_kopecks=item.acquiring_kopecks,
            logistics_kopecks=item.logistics_kopecks, advertising_kopecks=item.promotion_kopecks))


EXAMPLE = {'sale_dt': '2026-12-05', 'warehouse_id': 1, 'nm_id': 'WB-DEMO', 'qty': 1,
           'retail_price_kopecks': 170000, 'acquiring_kopecks': 22000, 'logistics_kopecks': 12000}
