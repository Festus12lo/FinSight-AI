"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { createRecurringRule } from "@/lib/api";
import type { Account, RecurringRule } from "@/lib/types";

const CATEGORIES = [
  "Subscriptions",
  "Mobile & Bills",
  "Housing",
  "Utilities",
  "SIP & Savings",
  "Healthcare",
  "Transport",
];

const RAILS = ["Auto-Debit", "UPI", "Credit Card", "NEFT/IMPS"];

interface RecurringModalProps {
  open: boolean;
  onClose: () => void;
  accounts: Account[];
  onCreated: () => void;
}

export function RecurringModal({
  open,
  onClose,
  accounts,
  onCreated,
}: RecurringModalProps) {
  const [accountId, setAccountId] = useState<number>(accounts[0]?.id ?? 1);
  const [merchant, setMerchant] = useState("");
  const [category, setCategory] = useState("Subscriptions");
  const [amount, setAmount] = useState("");
  const [cadence, setCadence] = useState<RecurringRule["cadence"]>("monthly");
  const [nextDueDate, setNextDueDate] = useState(new Date().toISOString().slice(0, 10));
  const [rail, setRail] = useState("Auto-Debit");
  const [isEmi, setIsEmi] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (open && accounts.length > 0 && !accounts.some((a) => a.id === accountId)) {
      setAccountId(accounts[0].id);
    }
  }, [open, accounts, accountId]);

  if (!open) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const amt = Number(amount);
    if (!merchant.trim() || Number.isNaN(amt) || amt <= 0) {
      setError("Enter a valid merchant and positive ₹ amount.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createRecurringRule({
        account_id: accountId,
        merchant: merchant.trim(),
        category,
        amount: amt,
        cadence,
        next_due_date: nextDueDate,
        autopay_rail: rail,
        is_emi: isEmi,
      });
      setMerchant("");
      setAmount("");
      setIsEmi(false);
      onCreated();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save recurring rule.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-base font-semibold text-on-surface">
            Add Recurring Bill / EMI / Subscription
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3 text-xs">
          <div>
            <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
              Merchant / Biller
            </label>
            <input
              type="text"
              required
              value={merchant}
              onChange={(e) => setMerchant(e.target.value)}
              placeholder="e.g. HDFC Car EMI, Netflix, Airtel Fiber"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Amount (₹)
              </label>
              <input
                type="number"
                step="0.01"
                required
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="1499"
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
              />
            </div>
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Cadence
              </label>
              <select
                value={cadence}
                onChange={(e) => setCadence(e.target.value as RecurringRule["cadence"])}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Category
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Next Due Date
              </label>
              <input
                type="date"
                required
                value={nextDueDate}
                onChange={(e) => setNextDueDate(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Account
              </label>
              <select
                value={accountId}
                onChange={(e) => setAccountId(Number(e.target.value))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Autopay Rail
              </label>
              <select
                value={rail}
                onChange={(e) => setRail(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                {RAILS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex items-center gap-2 pt-1 text-on-surface-variant">
            <input
              type="checkbox"
              checked={isEmi}
              onChange={(e) => setIsEmi(e.target.checked)}
            />
            Count as Loan / EMI fixed obligation (included in FOIR %)
          </label>

          {error && <p className="text-rose-400">{error}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-white/[0.12] px-4 py-2 text-on-surface-variant"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-40"
            >
              {busy ? "Saving..." : "Save Rule"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
