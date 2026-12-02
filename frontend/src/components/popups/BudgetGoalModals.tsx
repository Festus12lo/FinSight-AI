"use client";

import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Sparkles, Target, X } from "lucide-react";
import {
  applyBudgetRecommendations,
  createGoal,
  simulateSipML,
  upsertBudget,
} from "@/lib/api";
import { formatCurrency, formatCurrencyExact } from "@/lib/format";
import type { BudgetRecommendationItem, SipSimulateResponse } from "@/lib/types";

interface BudgetRecsModalProps {
  open: boolean;
  onClose: () => void;
  recommendations: BudgetRecommendationItem[];
  onApplied: () => void;
}

export function BudgetRecsModal({
  open,
  onClose,
  recommendations,
  onApplied,
}: BudgetRecsModalProps) {
  const [applying, setApplying] = useState(false);

  if (!open) return null;

  const totalSavings = recommendations.reduce((a, r) => a + r.potential_savings, 0);

  async function handleApplyAll() {
    setApplying(true);
    try {
      await applyBudgetRecommendations();
      onApplied();
      onClose();
    } finally {
      setApplying(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-xl rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-primary/15 p-2 text-primary">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-on-surface">
                AI Budget Recommendations
              </h3>
              <p className="text-xs text-on-surface-variant">
                Potential monthly savings identified:{" "}
                <strong className="text-primary">{formatCurrencyExact(totalSavings)}</strong>
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 space-y-2.5 overflow-y-auto pr-1 text-xs">
          {recommendations.map((rec) => (
            <div
              key={rec.category}
              className="rounded-xl border border-white/[0.07] bg-surface-container-lowest p-3.5"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-on-surface">{rec.category}</span>
                <div className="font-mono">
                  <span className="text-on-surface-variant">
                    Avg {formatCurrency(rec.avg_monthly_spend)} →{" "}
                  </span>
                  <span className="font-semibold text-primary">
                    {formatCurrency(rec.recommended_limit)}
                  </span>
                </div>
              </div>
              <p className="mt-1 text-on-surface-variant">{rec.rationale}</p>
            </div>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2 text-xs">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-white/[0.12] px-4 py-2 text-on-surface-variant"
          >
            Close
          </button>
          <button
            type="button"
            disabled={applying}
            onClick={() => void handleApplyAll()}
            className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-50"
          >
            {applying ? "Applying..." : "Apply Recommended Limits"}
          </button>
        </div>
      </div>
    </div>
  );
}

interface EditBudgetModalProps {
  category: string | null;
  currentLimit: number;
  onClose: () => void;
  onSaved: () => void;
}

export function EditBudgetModal({
  category,
  currentLimit,
  onClose,
  onSaved,
}: EditBudgetModalProps) {
  const [limit, setLimit] = useState(String(currentLimit || 500));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setLimit(String(currentLimit || 500));
  }, [category, currentLimit]);

  if (!category) return null;

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!category) return;
    const val = Number(limit);
    if (Number.isNaN(val) || val <= 0) return;
    setSaving(true);
    try {
      await upsertBudget(category, val);
      onSaved();
      onClose();
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-sm rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-on-surface">
            Edit Limit: {category}
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <form onSubmit={handleSave} className="space-y-4 text-xs">
          <div>
            <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
              Monthly Limit (₹)
            </label>
            <input
              type="number"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-white/[0.12] px-4 py-2 text-on-surface-variant"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary"
            >
              {saving ? "Saving..." : "Save Limit"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface GoalSimulatorModalProps {
  open: boolean;
  onClose: () => void;
  isStudentMode: boolean;
  onGoalCreated: () => void;
}

export function GoalSimulatorModal({
  open,
  onClose,
  isStudentMode,
  onGoalCreated,
}: GoalSimulatorModalProps) {
  const [title, setTitle] = useState(isStudentMode ? "Laptop / Exam Fund" : "Wealth Freedom SIP");
  const [monthly, setMonthly] = useState(isStudentMode ? 250 : 15000);
  const [stepUp, setStepUp] = useState(10);
  const [years, setYears] = useState(isStudentMode ? 2 : 5);
  const [cagr, setCagr] = useState(isStudentMode ? 8 : 12);
  const [sim, setSim] = useState<SipSimulateResponse | null>(null);
  const [savingGoal, setSavingGoal] = useState(false);

  useEffect(() => {
    setTitle(isStudentMode ? "Laptop / Exam Fund" : "Wealth Freedom SIP");
    setMonthly(isStudentMode ? 250 : 15000);
    setYears(isStudentMode ? 2 : 5);
    setCagr(isStudentMode ? 8 : 12);
  }, [isStudentMode]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    simulateSipML({
      initial_corpus: 0,
      monthly_contribution: monthly,
      annual_step_up_pct: stepUp,
      years,
      expected_cagr_pct: cagr,
    })
      .then((res) => {
        if (active) setSim(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [open, monthly, stepUp, years, cagr]);

  if (!open) return null;

  async function handleSaveGoal() {
    if (!sim) return;
    setSavingGoal(true);
    try {
      await createGoal({
        title: title.trim() || "Savings Goal",
        target_amount: sim.final_p50,
        current_amount: 0,
        monthly_contribution: monthly,
      });
      onGoalCreated();
      onClose();
    } finally {
      setSavingGoal(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-secondary/15 p-2 text-secondary">
              <Target className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-on-surface">
                {isStudentMode
                  ? "Micro-Goal & Pocket-Savings Simulator"
                  : "SIP Step-Up Monte Carlo Simulator"}
              </h3>
              <p className="text-xs text-on-surface-variant">
                1,000-path vectorized Monte Carlo projection (10th / 50th / 90th percentile)
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 text-xs">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <label className="space-y-1">
              <span className="font-mono text-[10px] uppercase text-on-surface-variant">
                Monthly (₹)
              </span>
              <input
                type="number"
                min={50}
                step={isStudentMode ? 50 : 500}
                value={monthly}
                onChange={(e) => setMonthly(Math.max(50, Number(e.target.value)))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 font-mono text-on-surface"
              />
            </label>
            <label className="space-y-1">
              <span className="font-mono text-[10px] uppercase text-on-surface-variant">
                Step-Up (%/yr)
              </span>
              <input
                type="number"
                min={0}
                max={40}
                value={stepUp}
                onChange={(e) => setStepUp(Math.max(0, Number(e.target.value)))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 font-mono text-on-surface"
              />
            </label>
            <label className="space-y-1">
              <span className="font-mono text-[10px] uppercase text-on-surface-variant">
                Horizon (Yrs)
              </span>
              <input
                type="number"
                min={1}
                max={30}
                value={years}
                onChange={(e) => setYears(Math.max(1, Number(e.target.value)))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 font-mono text-on-surface"
              />
            </label>
            <label className="space-y-1">
              <span className="font-mono text-[10px] uppercase text-on-surface-variant">
                Return (% CAGR)
              </span>
              <input
                type="number"
                min={1}
                max={25}
                value={cagr}
                onChange={(e) => setCagr(Math.max(1, Number(e.target.value)))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 font-mono text-on-surface"
              />
            </label>
          </div>

          {sim && (
            <>
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3">
                  <p className="font-mono text-[10px] uppercase text-on-surface-variant">
                    Total Contributed
                  </p>
                  <p className="mt-1 font-mono text-base font-semibold text-on-surface">
                    {formatCurrency(sim.final_invested)}
                  </p>
                </div>
                <div className="rounded-xl border border-primary/25 bg-primary/5 p-3">
                  <p className="font-mono text-[10px] uppercase text-primary">
                    Median Outcome (P50)
                  </p>
                  <p className="mt-1 font-mono text-base font-semibold text-primary">
                    {formatCurrency(sim.final_p50)}
                  </p>
                </div>
                <div className="rounded-xl border border-secondary/25 bg-secondary/5 p-3">
                  <p className="font-mono text-[10px] uppercase text-secondary">
                    Optimistic (P90)
                  </p>
                  <p className="mt-1 font-mono text-base font-semibold text-secondary">
                    {formatCurrency(sim.final_p90)}
                  </p>
                </div>
              </div>

              <div className="h-52 w-full rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={sim.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                    <XAxis
                      dataKey="year"
                      tickFormatter={(y) => `Yr ${y}`}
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
                        fontSize: "11px",
                      }}
                      formatter={(val, name) => [formatCurrency(Number(val ?? 0)), String(name)]}
                    />
                    <Area type="monotone" dataKey="p90_corpus" name="P90" stroke="#4cd7f6" fill="#4cd7f6" fillOpacity={0.12} />
                    <Area type="monotone" dataKey="p50_corpus" name="Median P50" stroke="#4edea3" fill="#4edea3" fillOpacity={0.18} />
                    <Area type="monotone" dataKey="total_invested" name="Invested" stroke="#86948a" fill="#86948a" fillOpacity={0.08} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Goal title..."
              className="flex-1 rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
            />
            <button
              type="button"
              disabled={savingGoal || !sim}
              onClick={() => void handleSaveGoal()}
              className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-50"
            >
              {savingGoal ? "Saving..." : "Save as Goal"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
