"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Landmark, PauseCircle, PlayCircle, Plus, ShieldCheck, Trash2, TrendingUp } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { TransactionModal } from "@/components/popups/TransactionModal";
import {
  createHolding,
  createSipPlan,
  deleteHolding,
  deleteSipPlan,
  fetchAIInsights,
  fetchDashboard,
  fetchTaxSummary,
  fetchWealthSummary,
  saveTaxSummary,
  updateSipPlan,
} from "@/lib/api";
import { getToken } from "@/lib/auth";
import { formatCurrencyExact } from "@/lib/format";
import type {
  AIInsightsResponse,
  AssetClass,
  DashboardResponse,
  SipPlan,
  TaxSummary,
  WealthSummary,
} from "@/lib/types";

const ASSET_LABELS: Record<AssetClass, string> = {
  equity_mf: "Equity MF",
  elss: "ELSS (80C)",
  direct_equity: "Direct Equity",
  ppf: "PPF / EPF",
  fd: "FD / Liquid",
  gold: "Gold / SGB",
  other: "Other",
};

export default function WealthPage() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null);
  const [wealth, setWealth] = useState<WealthSummary | null>(null);
  const [tax, setTax] = useState<TaxSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [txModalOpen, setTxModalOpen] = useState(false);

  // Add Holding form state
  const [showHoldingForm, setShowHoldingForm] = useState(false);
  const [hName, setHName] = useState("");
  const [hClass, setHClass] = useState<AssetClass>("equity_mf");
  const [hAccountId, setHAccountId] = useState<number>(1);
  const [hInvested, setHInvested] = useState("");
  const [hValue, setHValue] = useState("");
  const [h80c, setH80c] = useState(false);

  // Add SIP form state
  const [showSipForm, setShowSipForm] = useState(false);
  const [sFund, setSFund] = useState("");
  const [sAccountId, setSAccountId] = useState<number>(1);
  const [sAmount, setSAmount] = useState("");
  const [sDay, setSDay] = useState("5");
  const [s80c, setS80c] = useState(false);

  // Tax form state
  const [grossIncome, setGrossIncome] = useState("0");
  const [hra, setHra] = useState("0");
  const [manual80c, setManual80c] = useState("0");
  const [nps, setNps] = useState("0");
  const [health80d, setHealth80d] = useState("0");
  const [homeLoan24b, setHomeLoan24b] = useState("0");
  const [savingTax, setSavingTax] = useState(false);
  const [actionError, setActionError] = useState("");

  const loadAll = useCallback(async () => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    try {
      const [d, i, w, t] = await Promise.all([
        fetchDashboard({ months: 12, forecastMonths: 4 }),
        fetchAIInsights(),
        fetchWealthSummary(),
        fetchTaxSummary("2026-27"),
      ]);
      setDashboard(d);
      setInsights(i);
      setWealth(w);
      setTax(t);

      if (d.accounts.length > 0) {
        const invAcc = d.accounts.find((a) => a.account_type === "investment" || a.account_type === "tax_vault");
        const defaultAcc = invAcc?.id ?? d.accounts[0].id;
        setHAccountId(defaultAcc);
        setSAccountId(defaultAcc);
      }

      setGrossIncome(String(t.annual_gross_income));
      setHra(String(t.hra_exemption));
      setManual80c(String(t.manual_80c));
      setNps(String(t.section_80ccd1b_nps));
      setHealth80d(String(t.section_80d_health));
      setHomeLoan24b(String(t.home_loan_interest_24b));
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

  async function handleAddHolding(e: React.FormEvent) {
    e.preventDefault();
    const inv = Number(hInvested);
    const val = Number(hValue);
    if (!hName.trim() || Number.isNaN(inv) || Number.isNaN(val)) return;
    setActionError("");
    try {
      await createHolding({
        account_id: hAccountId,
        name: hName.trim(),
        asset_class: hClass,
        invested_amount: inv,
        current_value: val,
        is_80c_eligible: h80c || hClass === "elss" || hClass === "ppf",
      });
      setHName("");
      setHInvested("");
      setHValue("");
      setH80c(false);
      setShowHoldingForm(false);
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save holding.");
    }
  }

  async function handleAddSip(e: React.FormEvent) {
    e.preventDefault();
    const amt = Number(sAmount);
    if (!sFund.trim() || Number.isNaN(amt) || amt <= 0) return;
    setActionError("");
    try {
      await createSipPlan({
        account_id: sAccountId,
        fund_name: sFund.trim(),
        monthly_amount: amt,
        sip_day: Math.min(28, Math.max(1, Number(sDay) || 5)),
        annual_step_up_pct: 10,
        is_80c_eligible: s80c,
      });
      setSFund("");
      setSAmount("");
      setS80c(false);
      setShowSipForm(false);
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to create SIP plan.");
    }
  }

  async function handleToggleSip(sip: SipPlan) {
    setActionError("");
    try {
      await updateSipPlan(sip.id, { status: sip.status === "active" ? "paused" : "active" });
      void loadAll();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update SIP.");
    }
  }

  async function handleSaveTax(e: React.FormEvent) {
    e.preventDefault();
    setSavingTax(true);
    setActionError("");
    try {
      const updated = await saveTaxSummary({
        financial_year: "2026-27",
        annual_gross_income: Number(grossIncome) || 0,
        regime_preference: "auto",
        hra_exemption: Number(hra) || 0,
        section_80c_manual: Number(manual80c) || 0,
        section_80ccd1b_nps: Number(nps) || 0,
        section_80d_health: Number(health80d) || 0,
        home_loan_interest_24b: Number(homeLoan24b) || 0,
      });
      setTax(updated);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to save tax profile.");
    } finally {
      setSavingTax(false);
    }
  }

  const pct80c = tax ? Math.min(100, Math.round((tax.total_80c_claimed / 150000) * 100)) : 0;

  return (
    <AppShell
      user={dashboard?.user ?? null}
      isStudentMode={isStudent}
      insightsData={insights}
      onQuickAdd={() => setTxModalOpen(true)}
      onPersonaChanged={() => void loadAll()}
    >
      {loading || !dashboard || !wealth || !tax ? (
        <div className="h-72 animate-pulse rounded-2xl bg-surface-container-low" />
      ) : (
        <div className="space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-widest text-primary">
                FinSight v2 · Wealth, XIRR &amp; Indian Tax Intelligence
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-on-surface">
                SIP Portfolio, Holdings &amp; FY {tax.financial_year} Tax Planner
              </h1>
              <p className="mt-1 text-xs text-on-surface-variant">
                Track mutual funds, ELSS/PPF 80C allocations, cash-flow XIRR, and Old vs. New Regime tax liability.
              </p>
            </div>
          </div>

          {actionError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
              {actionError}
            </div>
          )}

          {/* Wealth KPI Row */}
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/90 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Current Portfolio Value
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-on-surface">
                {formatCurrencyExact(wealth.total_current_value)}
              </p>
              <p className="mt-1 font-mono text-[11px] text-on-surface-variant">
                Invested: {formatCurrencyExact(wealth.total_invested)}
              </p>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/90 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Unrealized Gain &amp; XIRR
              </p>
              <p
                className={`mt-2 font-mono text-2xl font-semibold ${
                  wealth.unrealized_gain >= 0 ? "text-primary" : "text-rose-400"
                }`}
              >
                {formatCurrencyExact(wealth.unrealized_gain)}
              </p>
              <p className="mt-1 font-mono text-[11px] text-secondary">
                {wealth.unrealized_gain_pct.toFixed(1)}% abs ·{" "}
                {wealth.portfolio_xirr_pct !== null ? `${wealth.portfolio_xirr_pct.toFixed(1)}% XIRR` : "XIRR pending"}
              </p>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/90 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Active Monthly SIPs
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-secondary">
                {formatCurrencyExact(wealth.monthly_sip_commitment)}
              </p>
              <p className="mt-1 font-mono text-[11px] text-on-surface-variant">
                {wealth.sips.filter((s) => s.status === "active").length} active SIP mandates
              </p>
            </div>

            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/90 p-5">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Optimal Tax Regime ({tax.financial_year})
              </p>
              <p className="mt-2 font-mono text-2xl font-semibold text-primary">
                {tax.recommended_regime.toUpperCase()}
              </p>
              <p className="mt-1 font-mono text-[11px] text-on-surface-variant">
                Saves {formatCurrencyExact(tax.estimated_tax_savings)}/yr
              </p>
            </div>
          </section>

          {wealth.asset_allocation.length > 0 && (
            <section className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-5">
              <p className="mb-3 font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Asset Allocation Breakdown
              </p>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {wealth.asset_allocation.map((item) => (
                  <div
                    key={item.asset_class}
                    className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3 text-xs"
                  >
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span className="text-on-surface-variant">
                        {ASSET_LABELS[item.asset_class as AssetClass] ?? item.asset_class}
                      </span>
                      <span className="text-primary">{item.share_pct.toFixed(1)}%</span>
                    </div>
                    <p className="mt-1 font-mono font-semibold text-on-surface">
                      {formatCurrencyExact(item.current_value)}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Holdings + SIPs */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Holdings */}
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-primary" />
                  <h2 className="text-sm font-semibold text-on-surface">Investment Holdings</h2>
                </div>
                <button
                  type="button"
                  onClick={() => setShowHoldingForm((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-lg bg-primary-container px-3 py-1.5 text-xs font-semibold text-on-primary"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add Holding
                </button>
              </div>

              {showHoldingForm && (
                <form
                  onSubmit={handleAddHolding}
                  className="mb-4 space-y-2.5 rounded-xl border border-white/[0.1] bg-surface-container-lowest p-3.5 text-xs"
                >
                  <input
                    type="text"
                    required
                    value={hName}
                    onChange={(e) => setHName(e.target.value)}
                    placeholder="Fund / Asset name (e.g. Nifty Next 50 Direct)"
                    className="w-full rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 text-on-surface"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={hClass}
                      onChange={(e) => setHClass(e.target.value as AssetClass)}
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-2.5 py-1.5 text-on-surface"
                    >
                      {Object.entries(ASSET_LABELS).map(([val, lbl]) => (
                        <option key={val} value={val}>
                          {lbl}
                        </option>
                      ))}
                    </select>
                    <select
                      value={hAccountId}
                      onChange={(e) => setHAccountId(Number(e.target.value))}
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-2.5 py-1.5 text-on-surface"
                    >
                      {dashboard.accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      required
                      value={hInvested}
                      onChange={(e) => setHInvested(e.target.value)}
                      placeholder="Invested (₹)"
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 font-mono text-on-surface"
                    />
                    <input
                      type="number"
                      required
                      value={hValue}
                      onChange={(e) => setHValue(e.target.value)}
                      placeholder="Current Value (₹)"
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 font-mono text-on-surface"
                    />
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-1.5 text-on-surface-variant">
                      <input
                        type="checkbox"
                        checked={h80c}
                        onChange={(e) => setH80c(e.target.checked)}
                      />
                      80C Eligible (ELSS/PPF)
                    </label>
                    <button
                      type="submit"
                      className="rounded-lg bg-primary px-3 py-1 font-semibold text-on-primary"
                    >
                      Save
                    </button>
                  </div>
                </form>
              )}

              <div className="space-y-2.5 text-xs">
                {wealth.holdings.map((h) => (
                  <div
                    key={h.id}
                    className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3.5"
                  >
                    <div className="min-w-0 pr-3">
                      <div className="flex items-center gap-2">
                        <p className="truncate font-semibold text-on-surface">{h.name}</p>
                        {h.is_80c_eligible && (
                          <span className="shrink-0 rounded bg-primary/15 px-1.5 py-0.5 font-mono text-[9px] text-primary">
                            80C
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-on-surface-variant">
                        {ASSET_LABELS[h.asset_class]} · Inv {formatCurrencyExact(h.invested_amount)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2.5">
                      <div className="text-right font-mono">
                        <p className="font-semibold text-on-surface">{formatCurrencyExact(h.current_value)}</p>
                        <p className={`text-[11px] ${h.gain_amount >= 0 ? "text-primary" : "text-rose-400"}`}>
                          {h.gain_amount >= 0 ? "+" : ""}
                          {h.gain_pct.toFixed(1)}%
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={async () => {
                          await deleteHolding(h.id);
                          void loadAll();
                        }}
                        className="rounded p-1 text-on-surface-variant hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Active SIP Mandates */}
            <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
              <div className="mb-4 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Landmark className="h-4 w-4 text-secondary" />
                  <h2 className="text-sm font-semibold text-on-surface">Systematic Investment Plans (SIPs)</h2>
                </div>
                <button
                  type="button"
                  onClick={() => setShowSipForm((v) => !v)}
                  className="inline-flex items-center gap-1 rounded-lg border border-secondary/40 bg-secondary/10 px-3 py-1.5 text-xs font-semibold text-secondary"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add SIP
                </button>
              </div>

              {showSipForm && (
                <form
                  onSubmit={handleAddSip}
                  className="mb-4 space-y-2.5 rounded-xl border border-white/[0.1] bg-surface-container-lowest p-3.5 text-xs"
                >
                  <input
                    type="text"
                    required
                    value={sFund}
                    onChange={(e) => setSFund(e.target.value)}
                    placeholder="SIP Fund Name"
                    className="w-full rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 text-on-surface"
                  />
                  <div className="grid grid-cols-3 gap-2">
                    <input
                      type="number"
                      required
                      value={sAmount}
                      onChange={(e) => setSAmount(e.target.value)}
                      placeholder="Monthly ₹"
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 font-mono text-on-surface"
                    />
                    <input
                      type="number"
                      min={1}
                      max={28}
                      value={sDay}
                      onChange={(e) => setSDay(e.target.value)}
                      placeholder="Day (1-28)"
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-3 py-1.5 font-mono text-on-surface"
                    />
                    <select
                      value={sAccountId}
                      onChange={(e) => setSAccountId(Number(e.target.value))}
                      className="rounded-lg border border-white/[0.1] bg-surface-container px-2 py-1.5 text-on-surface"
                    >
                      {dashboard.accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-center justify-between">
                    <label className="flex items-center gap-1.5 text-on-surface-variant">
                      <input
                        type="checkbox"
                        checked={s80c}
                        onChange={(e) => setS80c(e.target.checked)}
                      />
                      ELSS / 80C Tax-Saving SIP
                    </label>
                    <button
                      type="submit"
                      className="rounded-lg bg-secondary px-3 py-1 font-semibold text-surface"
                    >
                      Save SIP
                    </button>
                  </div>
                </form>
              )}

              <div className="space-y-2.5 text-xs">
                {wealth.sips.map((s) => (
                  <div
                    key={s.id}
                    className={`flex items-center justify-between rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3.5 ${
                      s.status === "paused" ? "opacity-60" : ""
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-semibold text-on-surface">{s.fund_name}</p>
                        {s.is_80c_eligible && (
                          <span className="rounded bg-primary/15 px-1.5 py-0.5 font-mono text-[9px] text-primary">
                            80C
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-on-surface-variant">
                        Day {s.sip_day} monthly · +{s.annual_step_up_pct}% annual step-up
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-secondary">
                        {formatCurrencyExact(s.monthly_amount)}/mo
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleToggleSip(s)}
                        className="rounded p-1 text-on-surface-variant hover:text-secondary"
                        title={s.status === "active" ? "Pause SIP" : "Resume SIP"}
                      >
                        {s.status === "active" ? (
                          <PauseCircle className="h-3.5 w-3.5" />
                        ) : (
                          <PlayCircle className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          await deleteSipPlan(s.id);
                          void loadAll();
                        }}
                        className="rounded p-1 text-on-surface-variant hover:text-rose-400"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Indian Tax Regime Comparison (FY 2026-27) */}
          <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-6">
            <div className="mb-5 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold text-on-surface">
                Indian Income Tax Planner (FY {tax.financial_year}) · Old vs. New Regime
              </h2>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <form onSubmit={handleSaveTax} className="space-y-3 text-xs lg:col-span-5">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      Annual Gross Income (₹)
                    </label>
                    <input
                      type="number"
                      value={grossIncome}
                      onChange={(e) => setGrossIncome(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      HRA Exemption (₹)
                    </label>
                    <input
                      type="number"
                      value={hra}
                      onChange={(e) => setHra(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      Manual 80C (PF/LIC/etc.)
                    </label>
                    <input
                      type="number"
                      value={manual80c}
                      onChange={(e) => setManual80c(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      NPS 80CCD(1B) (max ₹50k)
                    </label>
                    <input
                      type="number"
                      value={nps}
                      onChange={(e) => setNps(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      80D Health Insurance (₹)
                    </label>
                    <input
                      type="number"
                      value={health80d}
                      onChange={(e) => setHealth80d(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                      Sec 24(b) Home Loan Int.
                    </label>
                    <input
                      type="number"
                      value={homeLoan24b}
                      onChange={(e) => setHomeLoan24b(e.target.value)}
                      className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                    />
                  </div>
                </div>

                <div className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-3">
                  <div className="flex items-center justify-between font-mono text-[11px]">
                    <span className="text-on-surface-variant">
                      Sec 80C Claimed (Auto ELSS/PPF: {formatCurrencyExact(tax.auto_80c_elss_ppf)})
                    </span>
                    <span className="text-primary">{formatCurrencyExact(tax.total_80c_claimed)} / ₹1.5L</span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-surface-container-highest">
                    <div className="h-full rounded-full bg-primary" style={{ width: `${pct80c}%` }} />
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={savingTax}
                  className="w-full rounded-lg bg-primary-container py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-50"
                >
                  {savingTax ? "Recalculating..." : "Recalculate & Save Tax Profile"}
                </button>
              </form>

              <div className="space-y-4 lg:col-span-7">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  {[tax.new_regime, tax.old_regime].map((reg) => {
                    const isBest = tax.recommended_regime === reg.regime;
                    return (
                      <div
                        key={reg.regime}
                        className={`rounded-xl border p-4 text-xs ${
                          isBest
                            ? "border-primary/40 bg-primary/5"
                            : "border-white/[0.07] bg-surface-container-lowest"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-on-surface">
                            {reg.regime === "new" ? "New Regime (Default)" : "Old Regime (Deductions)"}
                          </span>
                          {isBest && (
                            <span className="rounded-full bg-primary/20 px-2 py-0.5 font-mono text-[10px] text-primary">
                              Recommended
                            </span>
                          )}
                        </div>
                        <p className="mt-2 font-mono text-2xl font-semibold text-on-surface">
                          {formatCurrencyExact(reg.total_tax)}
                        </p>
                        <div className="mt-3 space-y-1 font-mono text-[11px] text-on-surface-variant">
                          <p>Deductions: {formatCurrencyExact(reg.total_deductions)}</p>
                          <p>Taxable: {formatCurrencyExact(reg.taxable_income)}</p>
                          <p>Base + 4% Cess: {formatCurrencyExact(reg.base_tax - reg.rebate_87a)} + {formatCurrencyExact(reg.cess_4pct)}</p>
                          <p>Effective Rate: {reg.effective_rate_pct.toFixed(1)}%</p>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="rounded-xl border border-white/[0.06] bg-surface-container-lowest p-4 text-xs">
                  <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-secondary">
                    AI Tax Optimization Insights
                  </p>
                  <ul className="space-y-1.5 text-on-surface-variant">
                    {tax.recommendations.map((rec, i) => (
                      <li key={i}>• {rec}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </div>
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
    </AppShell>
  );
}
