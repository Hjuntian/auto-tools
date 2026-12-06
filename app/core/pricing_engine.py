import math

from app.core.models import ProductRecord, Pricing


def select_best_carrier(p: ProductRecord, config: Pricing):
    if p.weight_g is None or any(v is None for v in p.dimensions):
        raise ValueError("missing_physical_data")
    choices = []
    for c in config.carriers:
        if not c.min_weight_g <= p.weight_g <= c.max_weight_g: continue
        if max(p.dimensions) > c.max_side_cm or sum(p.dimensions) > c.max_sum_sides_cm: continue
        charged = max(p.weight_g, math.prod(p.dimensions) / c.volumetric_divisor * 1000 if c.volumetric_divisor else 0)
        if charged > c.max_weight_g: continue
        steps = math.ceil(max(0, charged - c.base_weight_g) / c.step_weight_g - 1e-10)
        shipping = c.registration_fee_cny + c.base_fee_cny + steps * c.step_fee_cny
        choices.append((shipping, c.name, charged))
    if not choices: raise ValueError("no_available_carrier")
    return min(choices)


def round_price(value, mode):
    if mode == "ceil_10": return math.ceil(value / 10 - 1e-10) * 10
    if mode == "ending_9": return math.ceil((value - 9) / 10 - 1e-10) * 10 + 9
    if mode == "ending_90": return math.ceil((value - 90) / 100 - 1e-10) * 100 + 90
    return math.ceil(value - 1e-10)


def price_product(p: ProductRecord, config: Pricing):
    try:
        shipping, carrier, charged = select_best_carrier(p, config)
        if p.cost_cny is None: raise ValueError("missing_cost")
        fixed = p.cost_cny + config.domestic_shipping_cny + shipping + config.packaging_cost_cny
        if p.category in config.fragile_categories: fixed += config.fragile_extra_packaging_cny
        variable = sum(config.variable_rates.values()) + config.fx_buffer_rate
        denominator = 1 - variable
        if denominator <= 0: raise ValueError("denominator_non_positive")
        if config.mode == "margin_on_price":
            if denominator - config.target_margin_rate <= 0: raise ValueError("denominator_non_positive")
            minimum = fixed / (denominator - config.target_margin_rate)
        else:
            minimum = fixed * (1 + config.target_roi_rate) / denominator
        minimum = max(minimum, (fixed + config.min_profit_cny) / denominator)
        price = round_price(minimum * config.cny_to_rub_rate, config.rounding_mode)
        if price > config.max_price_rub: raise ValueError("max_price_exceeded")
        cny = price / config.cny_to_rub_rate
        profit = cny * denominator - fixed
        metric = profit / cny if config.mode == "margin_on_price" else profit / fixed
        target = config.target_margin_rate if config.mode == "margin_on_price" else config.target_roi_rate
        if profit + 1e-8 < config.min_profit_cny or metric + 1e-8 < target: raise ValueError("reverse_verification_failed")
        p.selected_carrier, p.shipping_cny, p.charge_weight_g = carrier, shipping, charged
        p.fixed_cost_cny, p.price_rub, p.profit_cny = fixed, price, profit
        p.margin, p.roi = profit / cny, profit / fixed
        return True
    except ValueError as exc:
        p.status = "pricing_fail"; p.reasons.append(str(exc)); return False
