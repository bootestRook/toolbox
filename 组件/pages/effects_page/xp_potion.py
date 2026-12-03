"""Input semantics for the experience-potion coefficient."""
import math


def parse_bonus(value):
    if isinstance(value, bool):
        raise ValueError('请输入 0 至 100 的加成系数。')
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError('请输入数字，例如 1 表示增加 100%。') from None
    if not math.isfinite(result) or not 0 <= result <= 100:
        raise ValueError('请输入 0 至 100 的加成系数。')
    return result
