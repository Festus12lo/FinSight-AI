"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Cpu, TrendingDown, TrendingUp } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AnomalyDetailModal } from "@/components/popups/AnomalyDetailModal";
import { MlDiagnosticsModal } from "@/components/popups/MlDiagnosticsModal";
import { TransactionModal } from "@/components/popups/TransactionModal";
import { fetchAIInsights, fetchDashboard, fetchMLInsights } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { formatCurrency, formatCurrencyExact } from "@/lib/format";
import type {
  AIInsightsResponse,
  AlertItem,
  DashboardResponse,
  MLInsightsResponse,
} from "@/lib/types";

export default function PredictionsPage() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [ml, setMl] = useState<MLInsightsResponse | null>(null);
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null);
  const [chartView, setChartView] = useState<"monthly" | "daily">("monthly");
  const [loading, setLoading] = useState(true);

  const [mlModalOpen, setMlModalOpen] = useState(false);
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);
  const [txModalOpen, setTxModalOpen] = useState(false);

  const loadAll = useCallback(async () => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    try {
      const [d, m, i] = await Promise.all([
        fetchDashboard({ months: 12, forecastMonths: 4 }),
        fetchMLInsights(),
        fetchAIInsights(),
      ]);
      setDashboard(d);
      setMl(m);
      setInsights(i);
      if (d.kpis.is_student_mode) {
        setChartView("daily");
      }
    } catch (err) {
      if (err instanceof Error && err.message === "UNAUTHORIZED") {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const isStudent = dashboard?.kpis.is_student_mode ?? true;

  return (
    <AppShell
      user={dashboard?.user ?? null}
      isStudentMode={isStudent}
      insightsData={insights}
      onQuickAdd={() => setTxModalOpen(true)}
      onPersonaChanged={() => void loadAll()}
    >
      {loading || !dashboard || !ml ? (
        <div className="h-72 animate-pulse rounded-2xl bg-surface-container-low" />
      ) : (
        <div className="space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-widest text-secondary">
                Modules 4 &amp; 5 · ML Prediction &amp; Anomaly Detection
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-on-surface">
                {isStudent ? "Allowance Burn & ML Forecast" : "Expense Prediction & Anomalies"}
              </h1>
              <p className="mt-1 text-xs text-on-surface-variant">
                Winning model: <strong className="text-on-surface">{ml.selected_model}</strong> ·
                MAE {formatCurrencyExact(ml.mae)} · KMeans regime:{" "}
                <strong className="text-primary">{ml.behavior_clusters.current_persona_cluster}</strong>
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setMlModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-secondary/35 bg-secondary/10 px-3 py-1.5 font-mono text-xs text-secondary transition hover:bg-secondary/20"
              >
                <Cpu className="h-3.5 w-3.5" />
                Model Metrics (MAE / RMSE)
              </button>
            </div>
          </div>

          {/* Primary Chart Card */}
          <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-on-surface">
                  {chartView === "daily"
                    ? "Daily Allowance Burn-Down vs. Safe Pace"
                    : "Predicted vs. Actual Monthly Expenditure"}
                </h2>
                <p className="text-xs text-on-surface-variant">
                  {chartView === "daily"
                    ? ml.projected_depletion_day
                      ? `Current burn risks running out around Day ${ml.projected_depletion_day}.`
                      : `Projected month-end leftover: ${formatCurrencyExact(ml.projected_month_end_balance)}`
                    : `Next-month forecast: ${formatCurrencyExact(ml.predicted_next_month_expense)}`}
                </p>
              </div>

              <div className="inline-flex rounded-full border border-white/[0.06] bg-surface-container-lowest p-0.5 font-mono text-[11px]">
                <button
                  type="button"
                  onClick={() => setChartView("daily")}
                  className={`rounded-full px-3 py-1 transition ${
                    chartView === "daily"
                      ? "bg-surface-container-high text-secondary"
                      : "text-on-surface-variant"
                  }`}
                >
                  Daily Burn
                </button>
                <button
                  type="button"
                  onClick={() => setChartView("monthly")}
                  className={`rounded-full px-3 py-1 transition ${
                    chartView === "monthly"
                      ? "bg-surface-container-high text-secondary"
                      : "text-on-surface-variant"
                  }`}
                >
                  Predicted vs Actual
                </button>
              </div>
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                {chartView === "daily" ? (
                  <ComposedChart data={ml.daily_burn_curve}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                    <XAxis
                      dataKey="day"
                      tickFormatter={(d) => `D${d}`}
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
                        borderRadius: "8px",
                        fontFamily: "JetBrains Mono",
                        fontSize: "12px",
                      }}
                      formatter={(val, name) => [formatCurrencyExact(Number(val ?? 0)), String(name)]}
                    />
                    <Line
                      type="monotone"
                      dataKey="safe_budget_line"
                      name="Safe Budget Slope"
                      stroke="#4edea3"
                      strokeDasharray="4 4"
                      dot={false}
                      strokeWidth={2}
                    />
                    <Line
                      type="monotone"
                      dataKey="projected_burn"
                      name="Projected Burn"
                      stroke="#f59e0b"
                      dot={false}
                      strokeWidth={2}
                    />
                    <Line
                      type="monotone"
                      dataKey="cumulative_spend"
                      name="Actual Spend"
                      stroke="#4cd7f6"
                      strokeWidth={2.5}
                      dot={{ r: 2.5 }}
                    />
                  </ComposedChart>
                ) : (
                  <ComposedChart data={ml.predicted_vs_actual}>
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
                        borderRadius: "8px",
                        fontFamily: "JetBrains Mono",
                        fontSize: "12px",
                      }}
                      formatter={(val, name) => [formatCurrencyExact(Number(val ?? 0)), String(name)]}
                    />
                    <Bar
                      dataKey="actual_expense"
                      name="Actual Expense"
                      fill="#10b981"
                      radius={[4, 4, 0, 0]}
                      barSize={18}
                    />
                    <Line
                      type="monotone"
                      dataKey="predicted_expense"
                      name={`ML Predicted (${ml.selected_model})`}
                      stroke="#4cd7f6"
                      strokeWidth={2.5}
                      dot={{ r: 3 }}
                    />
                  </ComposedChart>
                )}
              </ResponsiveContainer>
            </div>
          </div>

          {/* Bottom Split: Category Predictions & Unusual Spending Alerts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <h2 className="mb-1 text-sm font-semibold text-on-surface">
                Category-Wise Next-Month Predictions
              </h2>
              <p className="mb-4 text-xs text-on-surface-variant">
                Ridge regression trend per spending category
              </p>
              <div className="space-y-2.5 text-xs">
                {ml.category_forecasts.slice(0, 6).map((cat) => (
                  <div
                    key={cat.category}
                    className="flex items-center justify-between rounded-xl border border-white/[0.05] bg-surface-container-lowest px-4 py-3"
                  >
                    <div className="flex items-center gap-2.5">
                      {cat.trend_direction === "rising" ? (
                        <TrendingUp className="h-3.5 w-3.5 text-amber-400" />
                      ) : (
                        <TrendingDown className="h-3.5 w-3.5 text-primary" />
                      )}
                      <div>
                        <p className="font-medium text-on-surface">{cat.category}</p>
                        <p className="font-mono text-[10px] text-on-surface-variant">
                          Last: {formatCurrencyExact(cat.last_month_actual)}
                        </p>
                      </div>
                    </div>
                    <span className="font-mono font-semibold text-secondary">
                      {formatCurrencyExact(cat.predicted_next_month)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <h2 className="mb-1 text-sm font-semibold text-on-surface">
                Unusual Spending Alerts (IsolationForest)
              </h2>
              <p className="mb-4 text-xs text-on-surface-variant">
                Click any alert to inspect details and mark legitimate or dismiss
              </p>
              <div className="space-y-2.5 text-xs">
                {ml.anomalies.length === 0 ? (
                  <p className="text-on-surface-variant">No unusual spending detected.</p>
                ) : (
                  ml.anomalies.slice(0, 6).map((alert) => (
                    <button
                      key={alert.id}
                      type="button"
                      onClick={() => setSelectedAlert(alert)}
                      className="flex w-full items-center justify-between rounded-xl border border-white/[0.06] bg-surface-container-lowest px-4 py-3 text-left transition hover:border-amber-400/50"
                    >
                      <div className="min-w-0 pr-3">
                        <div className="flex items-center gap-2">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                          <span className="truncate font-medium text-on-surface">
                            {alert.merchant ?? "Transaction"}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                              alert.status === "open"
                                ? "bg-amber-500/15 text-amber-300"
                                : "bg-surface-container-high text-on-surface-variant"
                            }`}
                          >
                            {alert.status}
                          </span>
                        </div>
                        <p className="mt-1 truncate text-[11px] text-on-surface-variant">
                          {alert.reason}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-amber-300">
                        {alert.severity_score.toFixed(0)}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      <MlDiagnosticsModal
        open={mlModalOpen}
        onClose={() => setMlModalOpen(false)}
        ml={ml}
      />

      <AnomalyDetailModal
        alert={selectedAlert}
        onClose={() => setSelectedAlert(null)}
        onUpdated={() => void loadAll()}
      />

      {dashboard && (
        <TransactionModal
          open={txModalOpen}
          onClose={() => setTxModalOpen(false)}
          accounts={dashboard.accounts}
          onSuccess={() => void loadAll()}
        />
      )}
    </AppShell>
  );
}
