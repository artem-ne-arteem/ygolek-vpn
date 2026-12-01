export type Plan = {
  id: string;
  title: string;
  days: number;
  trafficGb: number | null; // null = безлимит
  trafficLabel: string;
  priceStars: number;
  priceRub: number; // цена при оплате картой / СБП
  priceLabel: string;
  highlighted?: boolean;
};

// Держи в синхроне с bot/bot/plans.py — покупка происходит и в боте, и
// с сайта (через checkout, который тоже платит Stars), поэтому цены и
// объёмы трафика должны совпадать 1:1.
export const DEVICE_LIMIT = 5;

export const PLANS: Plan[] = [
  {
    id: "1m",
    title: "1 месяц",
    days: 30,
    trafficGb: null,
    trafficLabel: `безлимит · до ${DEVICE_LIMIT} устройств`,
    priceStars: 100,
    priceRub: 150,
    priceLabel: "100 ⭐ / мес",
  },
];

// Показывается, если на сервере не заданы PLATEGA_MERCHANT_ID / PLATEGA_SECRET
export const CARD_PAYMENT_STUB =
  "Оплата картой и СБП временно недоступна — мы её подключаем. Пока можно оплатить звёздами Telegram.";

export function getPlan(id: string): Plan | undefined {
  return PLANS.find((p) => p.id === id);
}

export function withPlanPrices(plan: Plan, prices: { priceRub: number; priceStars: number }): Plan {
  return { ...plan, ...prices, priceLabel: `${prices.priceRub} ₽ / мес` };
}

export const TRIAL_DAYS = 7;
export const TRIAL_TRAFFIC_GB = 5;

export const TRIAL = {
  // Держи в синхроне с TRIAL_ENABLED / TRIAL_DAYS в bot/bot/plans.py
  enabled: true,
  days: TRIAL_DAYS,
  trafficLabel: `${TRIAL_TRAFFIC_GB} ГБ`,
};

export const BOT_USERNAME =
  process.env.NEXT_PUBLIC_BOT_USERNAME || "ygolek_vpn_bot";

export function botDeepLink(planId?: string) {
  const base = `https://t.me/${BOT_USERNAME}`;
  return planId ? `${base}?start=plan_${planId}` : base;
}
