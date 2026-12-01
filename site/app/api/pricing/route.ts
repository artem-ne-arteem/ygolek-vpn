import { NextResponse } from "next/server";
import { getPlanPrices } from "@/lib/db";
import { PLANS, withPlanPrices } from "@/lib/plans";

export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json({ plan: withPlanPrices(PLANS[0], await getPlanPrices()) });
}
