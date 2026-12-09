"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Plus, Search, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CsvImportModal } from "@/components/popups/CsvImportModal";
import { TransactionModal } from "@/components/popups/TransactionModal";
import { fetchAIInsights, fetchDashboard, fetchTransactions } from "@/lib/api";
import { getToken } from "@/lib/auth";
import { formatCurrencyExact } from "@/lib/format";
import type {
  AIInsightsResponse,
  DashboardResponse,
  Transaction,
} from "@/lib/types";

const PAGE_LIMIT = 12;

export default function LedgerPage() {
  const router = useRouter();
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [insights, setInsights] = useState<AIInsightsResponse | null>(null);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [total, setTotal] = useState(0);

  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [rail, setRail] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);

  const [txModalOpen, setTxModalOpen] = useState(false);
  const [editingTx, setEditingTx] = useState<Transaction | null>(null);
  const [csvOpen, setCsvOpen] = useState(false);

  const loadBase = useCallback(async () => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    try {
      const [d, i] = await Promise.all([
        fetchDashboard({ months: 12, forecastMonths: 4 }),
        fetchAIInsights(),
      ]);
      setDashboard(d);
      setInsights(i);
    } catch (err) {
      if (err instanceof Error && err.message === "UNAUTHORIZED") {
        router.replace("/login");
      }
    } finally {
      setLoading(false);
    }
  }, [router]);

  const loadTx = useCallback(async () => {
    if (!getToken()) return;
    try {
      const res = await fetchTransactions({
        search,
        category: category || null,
        paymentMethod: rail || null,
        limit: PAGE_LIMIT,
        offset,
      });
      setTransactions(res.items);
      setTotal(res.total);
    } catch {
      // Handled by base load auth check
    }
  }, [search, category, rail, offset]);

  useEffect(() => {
    void loadBase();
  }, [loadBase]);

  useEffect(() => {
    void loadTx();
  }, [loadTx]);

  const isStudent = dashboard?.kpis.is_student_mode ?? true;

  return (
    <AppShell
      user={dashboard?.user ?? null}
      isStudentMode={isStudent}
      insightsData={insights}
      onQuickAdd={() => {
        setEditingTx(null);
        setTxModalOpen(true);
      }}
      onPersonaChanged={() => {
        void loadBase();
        void loadTx();
      }}
    >
      {loading || !dashboard ? (
        <div className="h-72 animate-pulse rounded-2xl bg-surface-container-low" />
      ) : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-widest text-secondary">
                Module 2 · Smart Expense Management
              </p>
              <h1 className="mt-1 text-2xl font-semibold text-on-surface">
                Ledger &amp; Payment Rails
              </h1>
              <p className="mt-1 text-xs text-on-surface-variant">
                Click any row to edit, re-categorize, split with friends, or delete.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setCsvOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-surface-container-low px-3 py-1.5 text-on-surface transition hover:border-secondary/50"
              >
                <Upload className="h-3.5 w-3.5 text-secondary" />
                Import CSV / PDF
              </button>
              <button
                type="button"
                onClick={() => {
                  setEditingTx(null);
                  setTxModalOpen(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary-container px-3 py-1.5 font-semibold text-on-primary transition hover:bg-primary"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Entry
              </button>
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.07] bg-surface-container-low/85 p-5">
            <div className="mb-4 flex flex-wrap items-center gap-2.5 text-xs">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-outline" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setOffset(0);
                    setSearch(e.target.value);
                  }}
                  placeholder="Search merchant or UPI note..."
                  className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest py-2 pl-9 pr-3 text-on-surface focus:border-secondary focus:outline-none"
                />
              </div>

              <select
                value={category}
                onChange={(e) => {
                  setOffset(0);
                  setCategory(e.target.value);
                }}
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                <option value="">All Categories</option>
                {[
                  "Food & Dining",
                  "Groceries",
                  "Transport",
                  "Campus & Study",
                  "Mobile & Bills",
                  "Housing",
                  "Utilities",
                  "Subscriptions",
                  "Shopping",
                  "Travel",
                  "Healthcare",
                  "SIP & Savings",
                  "Income",
                ].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>

              <select
                value={rail}
                onChange={(e) => {
                  setOffset(0);
                  setRail(e.target.value);
                }}
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                <option value="">All Rails</option>
                {["UPI", "UPI Lite", "Cash", "Credit Card", "NEFT/IMPS", "Auto-Debit"].map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-white/[0.08] font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                    <th className="pb-3">Date</th>
                    <th className="pb-3">Merchant</th>
                    <th className="pb-3">Rail</th>
                    <th className="pb-3">Category</th>
                    <th className="pb-3 text-right">Amount (₹)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {transactions.map((tx) => (
                    <tr
                      key={tx.id}
                      onClick={() => {
                        setEditingTx(tx);
                        setTxModalOpen(true);
                      }}
                      className="cursor-pointer transition hover:bg-surface-container/60"
                    >
                      <td className="whitespace-nowrap py-3 font-mono text-[11px] text-on-surface-variant">
                        {tx.tx_date}
                      </td>
                      <td className="py-3">
                        <div className="flex items-center gap-2 font-medium text-on-surface">
                          <span>{tx.merchant}</span>
                          {tx.split_status === "owed_to_me" && (
                            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                              Split Owed
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-outline">{tx.description}</p>
                      </td>
                      <td className="py-3">
                        <span className="rounded-full bg-surface-container-high px-2 py-0.5 font-mono text-[10px] text-secondary">
                          {tx.payment_method}
                        </span>
                      </td>
                      <td className="py-3 text-on-surface-variant">{tx.category}</td>
                      <td
                        className={`whitespace-nowrap py-3 text-right font-mono font-semibold ${
                          tx.amount >= 0 ? "text-primary" : "text-rose-400"
                        }`}
                      >
                        {tx.amount >= 0 ? "+" : ""}
                        {formatCurrencyExact(tx.amount)}
                      </td>
                    </tr>
                  ))}
                  {transactions.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-on-surface-variant">
                        No transactions found. Add an entry or import a CSV statement.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-white/[0.06] pt-3 font-mono text-[11px] text-on-surface-variant">
              <span>
                Showing {transactions.length} of {total} entries
              </span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
                  className="rounded border border-white/[0.1] px-2.5 py-1 text-on-surface disabled:opacity-40"
                >
                  Prev
                </button>
                <button
                  type="button"
                  disabled={offset + PAGE_LIMIT >= total}
                  onClick={() => setOffset(offset + PAGE_LIMIT)}
                  className="rounded border border-white/[0.1] px-2.5 py-1 text-on-surface disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {dashboard && (
        <>
          <TransactionModal
            open={txModalOpen}
            onClose={() => {
              setTxModalOpen(false);
              setEditingTx(null);
            }}
            accounts={dashboard.accounts}
            initialTx={editingTx}
            onSuccess={() => {
              void loadBase();
              void loadTx();
            }}
          />

          <CsvImportModal
            open={csvOpen}
            onClose={() => setCsvOpen(false)}
            accounts={dashboard.accounts}
            onSuccess={() => {
              void loadBase();
              void loadTx();
            }}
          />
        </>
      )}
    </AppShell>
  );
}
