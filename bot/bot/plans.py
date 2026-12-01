"""Тарифная сетка. Меняешь тут — меняется и в боте, и в выдаче ключей."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Plan:
    id: str
    title: str
    days: int
    traffic_gb: int | None  # None = безлимит
    price_stars: int  # цена в Telegram Stars
    price_rub: int  # цена при оплате картой / СБП


# Лимит устройств на подписку — один на все тарифы, подписки от админа и триал
DEVICE_LIMIT = 5

# Докупка устройства: +1 к лимиту до конца текущей подписки
EXTRA_DEVICE_PRICE_STARS = 30
MAX_EXTRA_DEVICES = 5  # чтобы одна подписка не съела весь канал

# Целевая цена — 150 ₽ в месяц; в Stars это примерно 100 ⭐ (курс Stars
# плавает и зависит от платформы покупателя — сверяй при смене цены)
PLANS: list[Plan] = [
    Plan(id="1m", title="1 месяц", days=30, traffic_gb=None, price_stars=100, price_rub=150),
]

# Пробный период — один раз на аккаунт. False — выключить
TRIAL_ENABLED = True
TRIAL_DAYS = 7
TRIAL_TRAFFIC_GB = 5

# Рефералка: за каждых REFERRALS_FOR_REWARD друзей, оплативших подписку
# по ссылке, — REFERRAL_REWARD_DAYS дней бесплатно
REFERRALS_FOR_REWARD = 5
REFERRAL_REWARD_DAYS = 30


def get_plan(plan_id: str) -> Plan | None:
    return next((p for p in PLANS if p.id == plan_id), None)


def with_prices(plan: Plan, price_rub: int, price_stars: int) -> Plan:
    return replace(plan, price_rub=price_rub, price_stars=price_stars)
