"use client";

import { useEffect, useState } from "react";
import { Sparkles, Trash2, X } from "lucide-react";
import {
  createTransaction,
  deleteTransaction,
  predictCategoryML,
  updateTransaction,
} from "@/lib/api";
import type { Account, CategoryPredictResponse, Transaction } from "@/lib/types";

const CATEGORIES = [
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
];

const PAYMENT_RAILS = ["UPI", "UPI Lite", "Cash", "Credit Card", "Debit Card", "NEFT/IMPS", "Auto-Debit"];

interface TransactionModalProps {
  open: boolean;
  onClose: () => void;
  accounts: Account[];
  initialTx?: Transaction | null;
  onSuccess: () => void;
}

export function TransactionModal({
  open,
  onClose,
  accounts,
  initialTx,
  onSuccess,
}: TransactionModalProps) {
  const isEdit = Boolean(initialTx);
  const [accountId, setAccountId] = useState<number>(initialTx?.account_id ?? accounts[0]?.id ?? 1);
  const [txDate, setTxDate] = useState<string>(
    initialTx?.tx_date ?? new Date().toISOString().slice(0, 10)
  );
  const [merchant, setMerchant] = useState(initialTx?.merchant ?? "");
  const [description, setDescription] = useState(initialTx?.description ?? "");
  const [amount, setAmount] = useState(initialTx ? String(Math.abs(initialTx.amount)) : "");
  const [kind, setKind] = useState<"expense" | "income" | "sip_goal">(
    initialTx?.tx_type === "income" || initialTx?.tx_type === "sip_goal" ? initialTx.tx_type : "expense"
  );
  const [category, setCategory] = useState(initialTx?.category ?? "Food & Dining");
  const [paymentMethod, setPaymentMethod] = useState(initialTx?.payment_method ?? "UPI");
  const [isRecurring, setIsRecurring] = useState(initialTx?.is_recurring ?? false);
  const [splitStatus, setSplitStatus] = useState<"" | "owed_to_me" | "i_owe" | "settled">(
    initialTx?.split_status ?? ""
  );
  const [splitPerson, setSplitPerson] = useState(initialTx?.split_counterparty ?? "");
  const [mlHint, setMlHint] = useState<CategoryPredictResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setAccountId(initialTx?.account_id ?? accounts[0]?.id ?? 1);
    setTxDate(initialTx?.tx_date ?? new Date().toISOString().slice(0, 10));
    setMerchant(initialTx?.merchant ?? "");
    setDescription(initialTx?.description ?? "");
    setAmount(initialTx ? String(Math.abs(initialTx.amount)) : "");
    setKind(
      initialTx?.tx_type === "income" || initialTx?.tx_type === "sip_goal" ? initialTx.tx_type : "expense"
    );
    setCategory(initialTx?.category ?? "Food & Dining");
    setPaymentMethod(initialTx?.payment_method ?? "UPI");
    setIsRecurring(initialTx?.is_recurring ?? false);
    setSplitStatus(initialTx?.split_status ?? "");
    setSplitPerson(initialTx?.split_counterparty ?? "");
    setMlHint(null);
    setError("");
  }, [open, initialTx, accounts]);

  // Live ML auto-categorization as user types merchant name
  useEffect(() => {
    if (!open || isEdit || merchant.trim().length < 3 || kind === "income") {
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const numeric = Math.abs(Number(amount)) || 100;
        const pred = await predictCategoryML({
          merchant: merchant.trim(),
          description: description.trim(),
          amount: -numeric,
          payment_method: paymentMethod,
        });
        setMlHint(pred);
        setCategory(pred.category);
      } catch {
        // Ignore transient ML hint error
      }
    }, 350);
    return () => clearTimeout(timer);
  }, [open, isEdit, merchant, description, amount, paymentMethod, kind]);

  if (!open) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const numeric = Math.abs(Number(amount));
    if (!merchant.trim() || Number.isNaN(numeric) || numeric <= 0) {
      setError("Enter a valid merchant and positive ₹ amount.");
      return;
    }

    setSubmitting(true);
    setError("");
    const signedAmount = kind === "income" ? numeric : -numeric;
    const finalCat = kind === "income" ? "Income" : kind === "sip_goal" ? "SIP & Savings" : category;

    try {
      if (isEdit && initialTx) {
        await updateTransaction(initialTx.id, {
          account_id: accountId,
          tx_date: txDate,
          merchant: merchant.trim(),
          description: description.trim() || merchant.trim(),
          amount: signedAmount,
          category: finalCat,
          tx_type: initialTx.tx_type === "transfer" ? "transfer" : kind,
          payment_method: paymentMethod,
          is_recurring: isRecurring,
          split_status: splitStatus || null,
          split_counterparty: splitPerson.trim() || null,
        });
      } else {
        await createTransaction({
          account_id: accountId,
          tx_date: txDate,
          merchant: merchant.trim(),
          description: description.trim() || merchant.trim(),
          amount: signedAmount,
          category: finalCat,
          tx_type: kind,
          payment_method: paymentMethod,
          is_recurring: isRecurring,
          split_status: splitStatus || null,
          split_counterparty: splitPerson.trim() || null,
        });
      }
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save transaction.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    if (!initialTx) return;
    setSubmitting(true);
    try {
      await deleteTransaction(initialTx.id);
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-on-surface">
              {isEdit ? "Inspect / Edit Transaction" : "Add Transaction"}
            </h3>
            <p className="text-xs text-on-surface-variant">
              {isEdit
                ? "Update category, amount, or split status"
                : "Type a merchant name for automatic ML category prediction"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5 text-xs">
          <div className="grid grid-cols-3 gap-2">
            {(
              [
                { id: "expense", label: "Expense" },
                { id: "income", label: "Income / Allowance" },
                { id: "sip_goal", label: "Goal / SIP" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  setKind(opt.id);
                  if (opt.id === "income") setCategory("Income");
                  if (opt.id === "sip_goal") setCategory("SIP & Savings");
                }}
                className={`rounded-lg border py-2 font-medium transition ${
                  kind === opt.id
                    ? "border-secondary/60 bg-secondary/15 text-secondary"
                    : "border-white/[0.08] bg-surface-container-lowest text-on-surface-variant"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Account / Wallet
              </label>
              <select
                value={accountId}
                onChange={(e) => setAccountId(Number(e.target.value))}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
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
                Payment Rail
              </label>
              <select
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
              >
                {PAYMENT_RAILS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Date
              </label>
              <input
                type="date"
                value={txDate}
                onChange={(e) => setTxDate(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface focus:border-secondary focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Amount (₹)
              </label>
              <input
                type="number"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="150.00"
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface focus:border-secondary focus:outline-none"
              />
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="font-mono text-[10px] uppercase text-on-surface-variant">
                Merchant / Title
              </label>
              {mlHint && (
                <span className="inline-flex items-center gap-1 rounded-full bg-secondary/15 px-2 py-0.5 font-mono text-[10px] text-secondary">
                  <Sparkles className="h-2.5 w-2.5" />
                  ML: {mlHint.category} ({Math.round(mlHint.confidence * 100)}%)
                </span>
              )}
            </div>
            <input
              type="text"
              value={merchant}
              onChange={(e) => setMerchant(e.target.value)}
              placeholder="e.g. Campus Tapri Chai, Domino's, Blinkit"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Category
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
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
                Friend Split / IOU
              </label>
              <select
                value={splitStatus}
                onChange={(e) =>
                  setSplitStatus(e.target.value as "" | "owed_to_me" | "i_owe" | "settled")
                }
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
              >
                <option value="">Personal (No split)</option>
                <option value="owed_to_me">Friend owes me</option>
                <option value="i_owe">I owe friend</option>
                <option value="settled">Settled</option>
              </select>
            </div>
          </div>

          {splitStatus && (
            <div>
              <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                Friend Name
              </label>
              <input
                type="text"
                value={splitPerson}
                onChange={(e) => setSplitPerson(e.target.value)}
                placeholder="e.g. Rohit (Hostel)"
                className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              />
            </div>
          )}

          <div className="grid grid-cols-2 items-center gap-3">
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional description"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface focus:border-secondary focus:outline-none"
            />
            <label className="flex items-center gap-2 text-on-surface">
              <input
                type="checkbox"
                checked={isRecurring}
                onChange={(e) => setIsRecurring(e.target.checked)}
                className="accent-emerald-400"
              />
              Recurring monthly
            </label>
          </div>

          {error && <p className="text-rose-400">{error}</p>}

          <div className="flex items-center justify-between pt-2">
            {isEdit ? (
              <button
                type="button"
                onClick={() => void handleDelete()}
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-rose-300 hover:bg-rose-500/20"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </button>
            ) : (
              <div />
            )}

            <div className="flex gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-white/[0.12] px-4 py-2 text-on-surface-variant hover:bg-surface-container"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-50"
              >
                {submitting ? "Saving..." : isEdit ? "Update Entry" : "Save Entry"}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
