from datetime import date

from pydantic import BaseModel, ConfigDict

from ..catalog import Name
from ..inventory import Money, Quantity
from . import MockLine, MockSale


class OzonPayload(BaseModel):
    model_config = ConfigDict(extra='forbid')
    operation_date: date
    warehouse_id: Quantity
    sku: Name
    quantity: Quantity
    price_kopecks: Money
    commission_kopecks: Money = 0
    delivery_kopecks: Money = 0
    advertising_kopecks: Money = 0


def adapt(payload):
    item = OzonPayload.model_validate(payload)
    return MockSale(source_date=item.operation_date, warehouse_id=item.warehouse_id,
        line=MockLine(external_product_id=item.sku, quantity=item.quantity,
            unit_price_kopecks=item.price_kopecks, commission_kopecks=item.commission_kopecks,
            logistics_kopecks=item.delivery_kopecks, advertising_kopecks=item.advertising_kopecks))


EXAMPLE = {'operation_date': '2026-12-05', 'warehouse_id': 1, 'sku': 'OZ-DEMO', 'quantity': 1,
           'price_kopecks': 150000, 'commission_kopecks': 20000, 'delivery_kopecks': 10000}
