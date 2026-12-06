import re
from datetime import date

from app.core.models import ProductRecord, ProfileConfig


def filter_product(p: ProductRecord, profile: ProfileConfig, today=None, allow_missing_weight=False):
    f = profile.filters
    if p.status == "error": return False
    def reject(reason): p.reasons.append(reason)
    if not p.title: reject("missing_title")
    if p.cost_cny is None: reject("missing_cost")
    elif not f.min_cost_cny <= p.cost_cny <= f.max_cost_cny: reject("cost_out_of_range")
    if p.weight_g is None:
        if not allow_missing_weight: p.warn("missing_weight：缺少含包装重量")
    elif p.weight_g > f.max_weight_g: reject("weight_exceeded")
    if any(v is None for v in p.dimensions): p.warn("missing_dimensions：缺少包装长宽高")
    else:
        if max(p.dimensions) > f.max_side_cm: reject("max_side_exceeded")
        if f.max_sum_sides_cm and sum(p.dimensions) > f.max_sum_sides_cm: reject("sum_sides_exceeded")
    if p.category not in profile.sourcing.target_categories:
        p.warn("category_unconfirmed：类目不在目标范围或未填写")
    if p.listed_date is None: p.warn("listed_date_unknown：新品时效待核实")
    else:
        days = ((today or date.today()) - p.listed_date).days
        if days < 0: p.warn("listed_date_in_future")
        elif days > profile.sourcing.max_listed_days: reject("listing_too_old")
    # 豁免只消去其实际覆盖的文字，禁止一个“支架”豁免全商品的电池/IP风险。
    text = p.title + " " + p.category
    scrubbed = text
    for pattern in f.whitelist_exceptions:
        scrubbed = re.sub(pattern, "", scrubbed, flags=re.I)
    for pattern in f.reject_patterns:
        if re.search(pattern, scrubbed, re.I): reject("禁售命中：" + pattern)
    for pattern in f.warning_patterns:
        if re.search(pattern, scrubbed, re.I): p.warn("风险词：" + pattern)
    if p.category in ("积木", "模型"):
        p.warn("资质与适用年龄待核实：14+文案不能替代认证审查")
    if p.reasons: p.status = "rejected"
    return not p.reasons
