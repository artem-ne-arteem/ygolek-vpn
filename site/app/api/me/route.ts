import { NextResponse } from "next/server";
import { getActiveSubscription, getPlanPrices, getUserByTgId } from "@/lib/db";
import { PLANS, withPlanPrices } from "@/lib/plans";
import { getPanelSubscriptionUrl } from "@/lib/h1panel";
import { getSession } from "@/lib/telegram-auth";

export async function GET() {
  const session = await getSession();
  if (!session.tgId) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }

  const user = await getUserByTgId(session.tgId);
  if (!user) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }

  const subscription = await getActiveSubscription(user.id);
  const plan = withPlanPrices(PLANS[0], await getPlanPrices());
  const key = subscription
    ? user.subscription_url ??
      (user.marzban_username ? await getPanelSubscriptionUrl(user.marzban_username).catch(() => null) : null)
    : null;

  return NextResponse.json({
    tgId: user.tg_id,
    username: user.username,
    trialUsed: user.trial_used,
    subscription: subscription
      ? { planId: subscription.plan_id, expiresAt: subscription.expires_at }
      : null,
    key,
    plan,
  });
}
