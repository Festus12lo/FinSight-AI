"use client";

import { useEffect, useState } from "react";
import { ArrowLeftRight, Plus, X } from "lucide-react";
import { createAccount, createTransfer } from "@/lib/api";
import type { Account } from "@/lib/types";

interface AccountTransferModalProps {
  open: boolean;
  initialTab?: "account" | "transfer";
  onClose: () => void;
  accounts: Account[];
  onSuccess: () => void;
}

export function AccountTransferModal({
  open,
  initialTab = "account",
  onClose,
  accounts,
  onSuccess,
}: AccountTransferModalProps) {
  const [tab, setTab] = useState<"account" | "transfer">(initialTab);
  const [name, setName] = useState("");
  const [accType, setAccType] = useState<Account["account_type"]>("checking");
  const [institution, setInstitution] = useState("");
  const [balance, setBalance] = useState("0");

  const [fromId, setFromId] = useState<number>(accounts[0]?.id ?? 1);
  const [toId, setToId] = useState<number>(accounts[1]?.id ?? accounts[0]?.id ?? 1);
  const [amount, setAmount] = useState("");
  const [txDate, setTxDate] = useState(new Date().toISOString().slice(0, 10));
  const [desc, setDesc] = useState("Account transfer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setTab(initialTab);
    setError("");
    if (accounts.length > 0) {
      setFromId(accounts[0].id);
      setToId(accounts[1]?.id ?? accounts[0].id);
    }
  }, [open, initialTab, accounts]);

  if (!open) return null;

  async function handleCreateAccount(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !institution.trim()) {
      setError("Enter account name and institution.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createAccount({
        name: name.trim(),
        account_type: accType,
        institution: institution.trim(),
        balance: Number(balance) || 0,
      });
      setName("");
      setInstitution("");
      setBalance("0");
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account.");
    } finally {
      setBusy(false);
    }
  }

  async function handleTransfer(e: React.FormEvent) {
    e.preventDefault();
    const amt = Number(amount);
    if (fromId === toId) {
      setError("Select two different accounts.");
      return;
    }
    if (Number.isNaN(amt) || amt <= 0) {
      setError("Enter a positive transfer amount.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createTransfer({
        from_account_id: fromId,
        to_account_id: toId,
        amount: amt,
        tx_date: txDate,
        description: desc.trim() || "Account transfer",
      });
      setAmount("");
      onSuccess();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Transfer failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="inline-flex rounded-lg bg-surface-container-lowest p-1 text-xs">
            <button
              type="button"
              onClick={() => setTab("account")}
              className={`inline-flex items-center gap-1 rounded-md px-3 py-1.5 font-medium ${
                tab === "account" ? "bg-surface-container-high text-primary" : "text-on-surface-variant"
              }`}
            >
              <Plus className="h-3.5 w-3.5" />
              Add Account
            </button>
            <button
              type="button"
              onClick={() => setTab("transfer")}
              className={`inline-flex items-center gap-1 rounded-md px-3 py-1.5 font-medium ${
                tab === "transfer" ? "bg-surface-container-high text-secondary" : "text-on-surface-variant"
              }`}
            >
              <ArrowLeftRight className="h-3.5 w-3.5" />
              Transfer Funds
            </button>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {tab === "account" ? (
          <form onSubmit={handleCreateAccount} className="space-y-3 text-xs">
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Account Name (e.g. ICICI Coral Savings)"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={accType}
                onChange={(e) => setAccType(e.target.value as Account["account_type"])}
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
              >
                <option value="checking">Checking / Savings</option>
                <option value="savings">UPI / High-Yield</option>
                <option value="investment">Brokerage / MF</option>
                <option value="tax_vault">Tax Vault (PPF/ELSS)</option>
                <option value="credit_card">Credit Card</option>
              </select>
              <input
                type="number"
                step="0.01"
                value={balance}
                onChange={(e) => setBalance(e.target.value)}
                placeholder="Opening Balance ₹"
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
              />
            </div>
            <input
              type="text"
              required
              value={institution}
              onChange={(e) => setInstitution(e.target.value)}
              placeholder="Institution (e.g. HDFC Bank, Zerodha, PhonePe)"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
            />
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
                className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary"
              >
                {busy ? "Saving..." : "Create Account"}
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleTransfer} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                  From
                </label>
                <select
                  value={fromId}
                  onChange={(e) => setFromId(Number(e.target.value))}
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
                  To
                </label>
                <select
                  value={toId}
                  onChange={(e) => setToId(Number(e.target.value))}
                  className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
                >
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <input
                type="number"
                step="0.01"
                required
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="Amount (₹)"
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
              />
              <input
                type="date"
                required
                value={txDate}
                onChange={(e) => setTxDate(e.target.value)}
                className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
              />
            </div>
            <input
              type="text"
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              placeholder="Note (e.g. Credit card bill payment)"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
            />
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
                disabled={busy || accounts.length < 2}
                className="rounded-lg bg-secondary px-4 py-2 font-semibold text-surface disabled:opacity-40"
              >
                {busy ? "Moving..." : "Execute Transfer"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
