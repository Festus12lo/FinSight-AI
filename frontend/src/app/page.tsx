"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowUpRight,
  Cpu,
  FileText,
  Sparkles,
  Wallet,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AnomalyDetailModal } from "@/components/popups/AnomalyDetailModal";
import { MlDiagnosticsModal } from "@/components/popups/MlDiagnosticsModal";
import { ReportExportModal } from "@/components/popups/ReportExportModal";
import { TransactionModal } from "@/components/popups/TransactionModal";
import { fetchAIInsights, fetchDashboard, fetchMLInsights } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { formatCurrency, formatCurrencyExact, formatPct } from "@/lib/format";
import type {
  AIInsightsResponse,
  AlertItem,
  DashboardResponse,
  MLInsightsResponse,
} from "@/lib/types";

export default function OverviewPage() {
  const router = useRouter();
  const [months, setMonths] = useState(6);
  const [trendMode, setTrendMode] = useState<"monthly" | "weekly">("monthly");
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [ml, setMl] = useState<MLInsightsResponse | null>(null);
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // Pop-ups
  const [txModalOpen, setTxModalOpen] = useState(false);
  const [mlModalOpen, setMlModalOpen] = useState(false);
  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);

  const loadAll = useCallback(async () => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    try {
      const [d, m, i] = await Promise.all([
        fetchDashboard({ months, forecastMonths: 4 }),
        fetchMLInsights(),
        fetchAIInsights(),
      ]);
      setDashboard(d);
      setMl(m);
      setInsights(i);
    } catch (err) {
      if (err instanceof Error && err.message === "UNAUTHORIZED") {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [months, router]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const kpis = dashboard?.kpis;
  const isStudent = kpis?.is_student_mode ?? true;
  const openAlerts = (ml?.anomalies ?? []).filter((a) => a.status === "open");

  const chartData =
    trendMode === "monthly"
      ? (dashboard?.cash_flow ?? []).map((p) => ({
          label: p.label,
          expenses: p.expenses,
          income: p.income,
        }))
      : (dashboard?.weekly_trend ?? []).map((w) => ({
          label: w.week_label,
          expenses: w.expenses,
          income: w.income,
        }));

  return (
    <AppShell
      user={dashboard?.user ?? null}
      isStudentMode={isStudent}
      insightsData={insights}
      onQuickAdd={() => setTxModalOpen(true)}
      onPersonaChanged={() => void loadAll()}
    >
      {loading || !dashboard || !kpis ? (
        <div className="space-y-6">
          <div className="h-24 animate-pulse rounded-2xl bg-surface-container-low" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-28 animate-pulse rounded-2xl bg-surface-container-low" />
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-8">
          {/* Minimal Hero */}
          <section className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-widest text-primary">
                {isStudent ? "Student Pocket-Money Mode" : "Personal Wealth Telemetry"}
              </p>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight text-on-surface">
                {dashboard.user.name.split("(")[0].trim()}
              </h1>
              <p className="mt-1 text-xs text-on-surface-variant">
                {isStudent
                  ? `Safe to spend ${formatCurrencyExact(kpis.daily_safe_spend)}/day for the remaining ${kpis.days_remaining_in_month} days.`
                  : `${kpis.emergency_runway_months.toFixed(1)} months liquid runway · ${kpis.foir_pct.toFixed(1)}% FOIR.`}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-full border border-white/[0.08] bg-surface-container-lowest p-0.5 font-mono text-[11px]">
                {[3, 6, 12].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setMonths(m)}
                    className={`rounded-full px-3 py-1 transition ${
                      months === m
                        ? "bg-surface-container-high font-medium text-secondary"
                        : "text-on-surface-variant hover:text-on-surface"
                    }`}
                  >
                    {m}M
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setReportModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-surface-container-low px-3 py-1.5 text-xs text-on-surface transition hover:border-secondary/50"
              >
                <FileText className="h-3.5 w-3.5 text-secondary" />
                Reports
              </button>
            </div>
          </section>

          {/* 4 Minimalist KPI Cards */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                {isStudent ? "Available Bank + UPI" : "Net Worth"}
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-on-surface">
                {formatCurrencyExact(
                  isStudent ? kpis.available_liquid_balance : kpis.net_worth
                )}
              </p>
              <p className="mt-2 font-mono text-[11px] text-primary">
                {formatPct(kpis.net_worth_mom_pct)} MoM
              </p>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                {isStudent ? "Daily Safe-to-Spend" : "Monthly Surplus"}
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-primary">
                {formatCurrencyExact(
                  isStudent ? kpis.daily_safe_spend : kpis.monthly_net_cash_flow
                )}
              </p>
              <p className="mt-2 font-mono text-[11px] text-on-surface-variant">
                {isStudent
                  ? `${kpis.days_remaining_in_month} days left this month`
                  : `${formatCurrency(kpis.monthly_income)} in · ${formatCurrency(kpis.monthly_expenses)} out`}
              </p>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Monthly Spend &amp; Savings
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-on-surface">
                {formatCurrencyExact(kpis.monthly_expenses)}
              </p>
              <p className="mt-2 font-mono text-[11px] text-secondary">
                {kpis.savings_rate_pct.toFixed(1)}% retained
              </p>
            </div>

            <button
              type="button"
              onClick={() => setMlModalOpen(true)}
              className="rounded-2xl border border-secondary/25 bg-surface-container-low/80 p-5 text-left transition hover:border-secondary/60"
            >
              <div className="flex items-center justify-between">
                <p className="font-mono text-[10px] uppercase tracking-wider text-secondary">
                  Next Month ML Forecast
                </p>
                <Cpu className="h-3.5 w-3.5 text-secondary" />
              </div>
              <p className="mt-2 font-mono text-2xl font-semibold text-on-surface">
                {formatCurrencyExact(ml?.predicted_next_month_expense ?? kpis.monthly_expenses)}
              </p>
              <p className="mt-2 font-mono text-[11px] text-on-surface-variant">
                {ml?.selected_model ?? "RandomForest"} · Tap for MAE/RMSE →
              </p>
            </button>
          </section>

          {/* Main Calm Split: 1 Chart + Actionable Pop-up Pills */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-6 lg:col-span-8">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold text-on-surface">
                    Spending &amp; Inflow Trend
                  </h2>
                  <p className="text-xs text-on-surface-variant">
                    Clean view of your {trendMode} cash trajectory
                  </p>
                </div>

                <div className="inline-flex rounded-full border border-white/[0.06] bg-surface-container-lowest p-0.5 font-mono text-[11px]">
                  <button
                    type="button"
                    onClick={() => setTrendMode("monthly")}
                    className={`rounded-full px-3 py-1 transition ${
                      trendMode === "monthly"
                        ? "bg-surface-container-high text-secondary"
                        : "text-on-surface-variant"
                    }`}
                  >
                    Monthly
                  </button>
                  <button
                    type="button"
                    onClick={() => setTrendMode("weekly")}
                    className={`rounded-full px-3 py-1 transition ${
                      trendMode === "weekly"
                        ? "bg-surface-container-high text-secondary"
                        : "text-on-surface-variant"
                    }`}
                  >
                    Weekly
                  </button>
                </div>
              </div>

              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData}>
                    <defs>
                      <linearGradient id="ovSpend" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#4cd7f6" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="#4cd7f6" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                    <XAxis
                      dataKey="label"
                      tick={{ fill: "#bbcabf", fontSize: 11, fontFamily: "JetBrains Mono" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      tickFormatter={(v) => formatCurrency(Number(v), true)}
                      tick={{ fill: "#bbcabf", fontSize: 11, fontFamily: "JetBrains Mono" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0a0e16",
                        borderColor: "rgba(76, 215, 246, 0.35)",
                        borderRadius: "10px",
                        fontFamily: "JetBrains Mono",
                        fontSize: "12px",
                      }}
                      formatter={(val, name) => [formatCurrencyExact(Number(val ?? 0)), String(name)]}
                    />
                    <Area
                      type="monotone"
                      dataKey="expenses"
                      name="Expenses"
                      stroke="#4cd7f6"
                      strokeWidth={2}
                      fill="url(#ovSpend)"
                    />
                    <Area
                      type="monotone"
                      dataKey="income"
                      name="Income / Allowance"
                      stroke="#4edea3"
                      strokeWidth={2}
                      fill="none"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Right Focus Strip — Opens Pop-ups & Deep Pages */}
            <div className="space-y-4 lg:col-span-4">
              <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-5">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                    UPI Micro-Spend Leaks
                  </span>
                  <Wallet className="h-3.5 w-3.5 text-primary" />
                </div>
                <p className="mt-2 font-mono text-xl font-semibold text-on-surface">
                  {formatCurrencyExact(ml?.upi_micro_leaks.total_amount ?? 0)}
                </p>
                <p className="mt-1 text-xs text-on-surface-variant">
                  {ml?.upi_micro_leaks.tx_count ?? 0} small orders (
                  {ml?.upi_micro_leaks.pct_of_monthly_inflow ?? 0}% of inflow)
                </p>
                {(kpis.upcoming_bills_30d ?? 0) > 0 && (
                  <p className="mt-2 border-t border-white/[0.06] pt-2 font-mono text-[11px] text-secondary">
                    Upcoming bills (30d): {formatCurrencyExact(kpis.upcoming_bills_30d ?? 0)}
                  </p>
                )}
              </div>

              <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/80 p-5">
                <div className="mb-3 flex items-center justify-between">
                  <span className="font-mono text-[10px] uppercase tracking-wider text-amber-300">
                    Unusual Spends ({openAlerts.length})
                  </span>
                  <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                </div>
                {openAlerts.length === 0 ? (
                  <p className="text-xs text-on-surface-variant">
                    No open IsolationForest spending anomalies.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {openAlerts.slice(0, 2).map((alert) => (
                      <button
                        key={alert.id}
                        type="button"
                        onClick={() => setSelectedAlert(alert)}
                        className="flex w-full items-center justify-between rounded-xl border border-amber-500/20 bg-amber-500/5 px-3 py-2.5 text-left text-xs transition hover:border-amber-400/50"
                      >
                        <span className="truncate font-medium text-on-surface">
                          {alert.merchant ?? "Unusual transaction"}
                        </span>
                        <span className="ml-2 shrink-0 font-mono text-amber-300">
                          Review →
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <Link
                  href="/predictions"
                  className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-surface-container-low p-3.5 transition hover:border-secondary/50"
                >
                  <span>ML &amp; Burn</span>
                  <ArrowUpRight className="h-3.5 w-3.5 text-secondary" />
                </Link>
                <Link
                  href="/budgets"
                  className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-surface-container-low p-3.5 transition hover:border-primary/50"
                >
                  <span>Goals &amp; Limits</span>
                  <Sparkles className="h-3.5 w-3.5 text-primary" />
                </Link>
              </div>
            </div>
          </section>
        </div>
      )}

      {dashboard && (
        <TransactionModal
          open={txModalOpen}
          onClose={() => setTxModalOpen(false)}
          accounts={dashboard.accounts}
          onSuccess={() => void loadAll()}
        />
      )}

      <MlDiagnosticsModal
        open={mlModalOpen}
        onClose={() => setMlModalOpen(false)}
        ml={ml}
      />

      <ReportExportModal
        open={reportModalOpen}
        onClose={() => setReportModalOpen(false)}
        dashboard={dashboard}
        ml={ml}
      />

      <AnomalyDetailModal
        alert={selectedAlert}
        onClose={() => setSelectedAlert(null)}
        onUpdated={() => void loadAll()}
      />
    </AppShell>
  );
}
