from datetime import date

from app.core.models import ProductRecord
from app.core.profile_manager import load_profile


def profile():
    return load_profile()


def product(**changes):
    values = dict(sku="A-1", title="亚克力收纳盒", category="家居", cost_cny=39, weight_g=400,
                  length_cm=20, width_cm=15, height_cm=10, listed_date=date.today())
    values.update(changes)
    return ProductRecord(**values)
