"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeftRight, CalendarClock, CheckCircle2, FileText, PauseCircle, PlayCircle, Plus, RefreshCw, Sparkles, Target, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AccountTransferModal } from "@/components/popups/AccountTransferModal";
import {
  BudgetRecsModal,
  EditBudgetModal,
  GoalSimulatorModal,
} from "@/components/popups/BudgetGoalModals";
import { RecurringModal } from "@/components/popups/RecurringModal";
import { ReportExportModal } from "@/components/popups/ReportExportModal";
import { TransactionModal } from "@/components/popups/TransactionModal";
import {
  deleteAccount,
  deleteGoal,
  deleteRecurringRule,
  detectRecurringRules,
  fetchAIInsights,
  fetchBudgets,
  fetchDashboard,
  fetchGoals,
  fetchMLInsights,
  fetchRecurringSummary,
  markRecurringPaid,
  updateGoal,
  updateRecurringRule,
} from "@/lib/api";
import { getToken } from "@/lib/auth";
import { formatCurrencyExact } from "@/lib/format";
import type {
  AIInsightsResponse,
  BudgetGoal,
  DashboardResponse,
  MLInsightsResponse,
  RecurringRule,
  RecurringSummary,
  SavingsGoal,
} from "@/lib/types";

export default function BudgetsPage() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [ml, setMl] = useState<MLInsightsResponse | null>(null);
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null);
  const [budgets, setBudgets] = useState<BudgetGoal[]>([]);
  const [goals, setGoals] = useState<SavingsGoal[]>([]);
  const [recurring, setRecurring] = useState<RecurringSummary | null>(null);
  const [loading, setLoading] = useState(true);

  // Pop-ups
  const [recsOpen, setRecsOpen] = useState(false);
  const [simOpen, setSimOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [txModalOpen, setTxModalOpen] = useState(false);
  const [recurringModalOpen, setRecurringModalOpen] = useState(false);
  const [accountModalTab, setAccountModalTab] = useState<"account" | "transfer" | null>(null);
  const [detecting, setDetecting] = useState(false);
  const [actionError, setActionError] = useState("");
  const [editingBudget, setEditingBudget] = useState<{
    category: string;
    limit: number;
  } | null>(null);

  const loadAll = useCallback(async () => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    try {
      const [d, m, i, b, g, r] = await Promise.all([
        fetchDashboard({ months: 12, forecastMonths: 4 }),
        fetchMLInsights(),
        fetchAIInsights(),
        fetchBudgets(),
        fetchGoals(),
        fetchRecurringSummary(),
      ]);
      setDashboard(d);
      setMl(m);
      setInsights(i);
      setBudgets(b);
      setGoals(g);
      setRecurring(r);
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

  async function handleDeposit(goal: SavingsGoal) {
    setActionError("");
    try {
      const step = isStudent ? 100 : 2500;
      await updateGoal(goal.id, {
        current_amount: Math.min(goal.target_amount, goal.current_amount + step),
      });
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update goal.");
    }
  }

  async function handleRemoveGoal(goalId: number) {
    setActionError("");
    try {
      await deleteGoal(goalId);
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to delete goal.");
    }
  }

  async function handleDetectRecurring() {
    setDetecting(true);
    setActionError("");
    try {
      const updated = await detectRecurringRules();
      setRecurring(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to detect recurring bills.");
    } finally {
      setDetecting(false);
    }
  }

  async function handleToggleRuleStatus(rule: RecurringRule) {
    setActionError("");
    try {
      const nextStatus = rule.status === "active" ? "paused" : "active";
      await updateRecurringRule(rule.id, { status: nextStatus });
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update rule status.");
    }
  }

  async function handleMarkPaid(ruleId: number) {
    setActionError("");
    try {
      await markRecurringPaid(ruleId);
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to mark bill paid.");
    }
  }

  async function handleDeleteRule(ruleId: number) {
    setActionError("");
    try {
      await deleteRecurringRule(ruleId);
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to delete recurring rule.");
    }
  }

  return (
    <AppShell
      user={dashboard?.user ?? null}
      isStudentMode={isStudent}
      insightsData={insights}
      onQuickAdd={() => setTxModalOpen(true)}
      onPersonaChanged={() => void loadAll()}
    >
      {loading || !dashboard ? (
        <div className="h-72 animate-pulse rounded-2xl bg-surface-container-low" />
      ) : (
        <div className="space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-widest text-primary">
                Modules 6 &amp; 8 · Smart Budgets, Goals &amp; Reports
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-on-surface">
                {isStudent ? "Allowance Limits & Micro-Goal Jars" : "Budgets, Wealth & Reports"}
              </h1>
              <p className="mt-1 text-xs text-on-surface-variant">
                Click any category to adjust its limit, or open pop-ups for AI budget advice &amp; PDF/CSV reports.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setRecsOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-primary/35 bg-primary/10 px-3 py-1.5 font-medium text-primary transition hover:bg-primary/20"
              >
                <Sparkles className="h-3.5 w-3.5" />
                AI Budget Recommendations
              </button>
              <button
                type="button"
                onClick={() => setReportOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-surface-container-low px-3 py-1.5 text-on-surface transition hover:border-secondary/50"
              >
                <FileText className="h-3.5 w-3.5 text-secondary" />
                Export PDF / CSV
              </button>
            </div>
          </div>

          {actionError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
              {actionError}
            </div>
          )}

          {/* Budgets + Savings Goals Split */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Budgets */}
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <h2 className="mb-1 text-sm font-semibold text-on-surface">
                Category Budgets
              </h2>
              <p className="mb-4 text-xs text-on-surface-variant">
                Click any row to edit monthly ₹ limit
              </p>

              <div className="space-y-3 text-xs">
                {budgets.map((b) => {
                  const over = b.spent_current_month > b.monthly_limit;
                  return (
                    <button
                      key={b.id}
                      type="button"
                      onClick={() =>
                        setEditingBudget({
                          category: b.category,
                          limit: b.monthly_limit,
                        })
                      }
                      className="block w-full rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3.5 text-left transition hover:border-secondary/40"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-on-surface">{b.category}</span>
                        <span className="font-mono">
                          <span className={over ? "text-rose-400" : "text-on-surface"}>
                            {formatCurrencyExact(b.spent_current_month)}
                          </span>
                          <span className="text-on-surface-variant">
                            {" "}
                            / {formatCurrencyExact(b.monthly_limit)}
                          </span>
                        </span>
                      </div>
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surface-container-highest">
                        <div
                          className={`h-full rounded-full ${
                            over ? "bg-rose-500" : "bg-primary"
                          }`}
                          style={{ width: `${Math.min(100, Math.max(4, b.utilization_pct))}%` }}
                        />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Savings Goals & Simulator */}
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-on-surface">
                    {isStudent ? "Micro-Goal Jars" : "Savings & Wealth Goals"}
                  </h2>
                  <p className="text-xs text-on-surface-variant">
                    Track progress or simulate new goals with Monte Carlo
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSimOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary-container px-3 py-1.5 text-xs font-semibold text-on-primary transition hover:bg-primary"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Goal / SIP Sim
                </button>
              </div>

              <div className="space-y-3 text-xs">
                {goals.map((g) => (
                  <div
                    key={g.id}
                    className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-4"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Target className="h-4 w-4 text-secondary" />
                        <div>
                          <p className="font-semibold text-on-surface">{g.title}</p>
                          <p className="font-mono text-[11px] text-on-surface-variant">
                            {formatCurrencyExact(g.current_amount)} of{" "}
                            {formatCurrencyExact(g.target_amount)} ({g.progress_pct}%)
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleDeposit(g)}
                          className="rounded border border-primary/30 bg-primary/10 px-2 py-1 font-mono text-[10px] text-primary hover:bg-primary/20"
                        >
                          +{isStudent ? "₹100" : "₹2.5k"}
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleRemoveGoal(g.id)}
                          className="rounded p-1 text-on-surface-variant hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-surface-container-highest">
                      <div
                        className="h-full rounded-full bg-secondary"
                        style={{ width: `${Math.max(4, g.progress_pct)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Recurring Bills, EMIs & Subscriptions (Phase 2) */}
          <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-2 text-sm font-semibold text-on-surface">
                  <CalendarClock className="h-4 w-4 text-secondary" />
                  Recurring Bills, EMIs &amp; Subscriptions
                </h2>
                <p className="mt-0.5 text-xs text-on-surface-variant">
                  Due next 30d: <strong className="font-mono text-on-surface">{formatCurrencyExact(recurring?.upcoming_30d_total ?? 0)}</strong>
                  {" · "}Monthly committed:{" "}
                  <strong className="font-mono text-primary">{formatCurrencyExact(recurring?.monthly_committed_total ?? 0)}</strong>
                  {(recurring?.emi_monthly_total ?? 0) > 0 && (
                    <> · EMIs: <strong className="font-mono text-amber-300">{formatCurrencyExact(recurring?.emi_monthly_total ?? 0)}</strong></>
                  )}
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={detecting}
                  onClick={() => void handleDetectRecurring()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-surface-container-lowest px-3 py-1.5 text-on-surface hover:border-secondary/50 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 text-secondary ${detecting ? "animate-spin" : ""}`} />
                  Detect from History
                </button>
                <button
                  type="button"
                  onClick={() => setRecurringModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary-container px-3 py-1.5 font-semibold text-on-primary hover:bg-primary"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Bill / EMI
                </button>
              </div>
            </div>

            {!recurring || recurring.rules.length === 0 ? (
              <p className="text-xs text-on-surface-variant">
                No recurring rules tracked yet. Click &quot;Detect from History&quot; or add a bill/subscription.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {recurring.rules.map((rule) => (
                  <div
                    key={rule.id}
                    className={`rounded-xl border border-white/[0.06] bg-surface-container-lowest p-4 text-xs ${
                      rule.status !== "active" ? "opacity-60" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-on-surface">{rule.merchant}</span>
                          {rule.is_emi && (
                            <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">
                              EMI
                            </span>
                          )}
                          <span className="rounded bg-surface-container-high px-1.5 py-0.5 font-mono text-[10px] text-on-surface-variant">
                            {rule.cadence}
                          </span>
                        </div>
                        <p className="mt-1 font-mono text-[11px] text-on-surface-variant">
                          {rule.category} · Due {rule.next_due_date} (
                          {rule.days_until_due >= 0 ? `in ${rule.days_until_due}d` : `${Math.abs(rule.days_until_due)}d ago`})
                        </p>
                      </div>
                      <span className="font-mono text-sm font-semibold text-on-surface">
                        {formatCurrencyExact(rule.amount)}
                      </span>
                    </div>

                    <div className="mt-3 flex items-center justify-between border-t border-white/[0.05] pt-2.5">
                      <span className="font-mono text-[10px] text-outline">
                        {rule.autopay_rail} · {rule.account_name ?? "Account"}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {rule.status === "active" && (
                          <button
                            type="button"
                            onClick={() => void handleMarkPaid(rule.id)}
                            className="inline-flex items-center gap-1 rounded border border-primary/30 bg-primary/10 px-2 py-1 font-mono text-[10px] text-primary hover:bg-primary/20"
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            Mark Paid
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void handleToggleRuleStatus(rule)}
                          className="rounded p-1 text-on-surface-variant hover:text-secondary"
                          title={rule.status === "active" ? "Pause" : "Resume"}
                        >
                          {rule.status === "active" ? (
                            <PauseCircle className="h-3.5 w-3.5" />
                          ) : (
                            <PlayCircle className="h-3.5 w-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDeleteRule(rule.id)}
                          className="rounded p-1 text-on-surface-variant hover:text-rose-400"
                          title="Delete rule"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Connected Accounts & Payment Rails */}
          <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-on-surface">
                Connected Accounts &amp; Payment Rails
              </h2>
              <div className="flex items-center gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => setAccountModalTab("transfer")}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-surface-container-lowest px-3 py-1.5 text-on-surface hover:border-secondary/50"
                >
                  <ArrowLeftRight className="h-3.5 w-3.5 text-secondary" />
                  Transfer Funds
                </button>
                <button
                  type="button"
                  onClick={() => setAccountModalTab("account")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary-container px-3 py-1.5 font-semibold text-on-primary hover:bg-primary"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Account
                </button>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {dashboard.accounts.map((acc) => (
                <div
                  key={acc.id}
                  className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-4"
                >
                  <div className="flex items-center justify-between">
                    <p className="font-mono text-[10px] uppercase text-on-surface-variant">
                      {acc.institution}
                    </p>
                    {dashboard.accounts.length > 1 && (
                      <button
                        type="button"
                        onClick={async () => {
                          await deleteAccount(acc.id);
                          void loadAll();
                        }}
                        className="rounded p-1 text-on-surface-variant hover:text-rose-400"
                        title="Delete account"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                  <p className="mt-1 truncate text-xs font-semibold text-on-surface">
                    {acc.name}
                  </p>
                  <p
                    className={`mt-2 font-mono text-lg font-semibold ${
                      acc.balance < 0 ? "text-rose-400" : "text-primary"
                    }`}
                  >
                    {formatCurrencyExact(acc.balance)}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <BudgetRecsModal
        open={recsOpen}
        onClose={() => setRecsOpen(false)}
        recommendations={ml?.budget_recommendations ?? []}
        onApplied={() => void loadAll()}
      />

      <EditBudgetModal
        category={editingBudget?.category ?? null}
        currentLimit={editingBudget?.limit ?? 500}
        onClose={() => setEditingBudget(null)}
        onSaved={() => void loadAll()}
      />

      <GoalSimulatorModal
        open={simOpen}
        onClose={() => setSimOpen(false)}
        isStudentMode={isStudent}
        onGoalCreated={() => void loadAll()}
      />

      <ReportExportModal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        dashboard={dashboard}
        ml={ml}
      />

      {dashboard && (
        <>
          <TransactionModal
            open={txModalOpen}
            onClose={() => setTxModalOpen(false)}
            accounts={dashboard.accounts}
            onSuccess={() => void loadAll()}
          />
          <RecurringModal
            open={recurringModalOpen}
            onClose={() => setRecurringModalOpen(false)}
            accounts={dashboard.accounts}
            onCreated={() => void loadAll()}
          />
          <AccountTransferModal
            open={accountModalTab !== null}
            initialTab={accountModalTab ?? "account"}
            onClose={() => setAccountModalTab(null)}
            accounts={dashboard.accounts}
            onSuccess={() => void loadAll()}
          />
        </>
      )}
    </AppShell>
  );
}
