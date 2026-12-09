"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Lock, Sparkles, Upload, X } from "lucide-react";
import { confirmStatementImport, previewStatementImport } from "@/lib/api";
import { formatCurrencyExact } from "@/lib/format";
import type {
  Account,
  CSVImportResponse,
  StatementPreviewResponse,
  StatementPreviewRow,
} from "@/lib/types";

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
  "Transfer",
];

interface EditableRow extends StatementPreviewRow {
  selected: boolean;
  edited_category: string;
}

interface CsvImportModalProps {
  open: boolean;
  onClose: () => void;
  accounts: Account[];
  onSuccess: () => void;
}

export function CsvImportModal({
  open,
  onClose,
  accounts,
  onSuccess,
}: CsvImportModalProps) {
  const [accountId, setAccountId] = useState<number>(accounts[0]?.id ?? 1);
  const [file, setFile] = useState<File | null>(null);
  const [pdfPassword, setPdfPassword] = useState("");
  const [needsPassword, setNeedsPassword] = useState(false);
  const [preview, setPreview] = useState<StatementPreviewResponse | null>(null);
  const [rows, setRows] = useState<EditableRow[]>([]);
  const [result, setResult] = useState<CSVImportResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (open && accounts.length > 0 && !accounts.some((a) => a.id === accountId)) {
      setAccountId(accounts[0].id);
    }
  }, [open, accounts, accountId]);

  if (!open) return null;

  async function runPreview(selected: File, targetAccountId: number, pwd?: string) {
    setBusy(true);
    setError("");
    try {
      const prev = await previewStatementImport(targetAccountId, selected, pwd || undefined);
      setPreview(prev);
      setNeedsPassword(false);
      setRows(
        prev.rows.map((r) => ({
          ...r,
          selected: !r.is_duplicate,
          edited_category: r.predicted_category,
        }))
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to parse statement.";
      if (msg.toLowerCase().includes("password")) {
        setNeedsPassword(true);
      }
      setError(msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleFileSelect(selected: File | null) {
    setFile(selected);
    setPreview(null);
    setRows([]);
    setResult(null);
    setError("");
    setNeedsPassword(false);
    if (!selected) return;
    await runPreview(selected, accountId, pdfPassword);
  }

  async function handleConfirmImport() {
    const selectedRows = rows.filter((r) => r.selected);
    if (selectedRows.length === 0) return;
    setBusy(true);
    setError("");
    try {
      const res = await confirmStatementImport({
        account_id: accountId,
        skip_duplicates: true,
        rows: selectedRows.map((r) => ({
          tx_date: r.tx_date,
          merchant: r.merchant,
          description: r.description,
          amount: r.amount,
          category: r.edited_category,
          tx_type:
            r.amount > 0
              ? r.edited_category === "Transfer"
                ? "transfer"
                : "income"
              : r.edited_category === "SIP & Savings"
              ? "sip_goal"
              : r.edited_category === "Transfer"
              ? "transfer"
              : "expense",
          payment_method: r.payment_method,
          reference_id: r.reference_id,
          dedup_hash: r.dedup_hash,
        })),
      });
      setResult(res);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Statement import failed.");
    } finally {
      setBusy(false);
    }
  }

  function resetAndClose() {
    setFile(null);
    setPdfPassword("");
    setNeedsPassword(false);
    setPreview(null);
    setRows([]);
    setResult(null);
    setError("");
    onClose();
  }

  const selectedCount = rows.filter((r) => r.selected).length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-3xl rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-on-surface">
              2-Step ML Bank &amp; UPI Statement Importer (CSV &amp; PDF)
            </h3>
            <p className="text-xs text-on-surface-variant">
              Upload HDFC/SBI/ICICI/Axis/UPI PDF or CSV → review duplicates &amp; ML categories → confirm
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {result ? (
          <div className="space-y-4 text-xs">
            <div className="flex items-center gap-2 rounded-xl border border-primary/30 bg-primary/10 p-4 text-primary">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>
                Imported <strong>{result.imported_count}</strong> transactions (
                {result.skipped_count} skipped, {result.duplicate_count ?? 0} duplicates blocked).
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(result.categories_assigned).map(([cat, cnt]) => (
                <span
                  key={cat}
                  className="rounded-full bg-surface-container-high px-3 py-1 font-mono text-[11px] text-on-surface"
                >
                  {cat}: {cnt}
                </span>
              ))}
            </div>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block font-mono text-[10px] uppercase text-on-surface-variant">
                  Target Account
                </label>
                <select
                  value={accountId}
                  onChange={(e) => {
                    const nextId = Number(e.target.value);
                    setAccountId(nextId);
                    if (file) void runPreview(file, nextId, pdfPassword);
                  }}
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
                  Statement File (.csv or .pdf)
                </label>
                <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.2] bg-surface-container-lowest px-4 py-2 hover:border-secondary/60">
                  <Upload className="h-4 w-4 text-secondary" />
                  <span className="truncate font-medium text-on-surface">
                    {file ? file.name : "Select .csv or .pdf statement"}
                  </span>
                  <input
                    type="file"
                    accept=".csv,text/csv,.pdf,application/pdf"
                    onChange={(e) => void handleFileSelect(e.target.files?.[0] ?? null)}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            {needsPassword && file && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3">
                <Lock className="h-4 w-4 shrink-0 text-amber-300" />
                <input
                  type="password"
                  value={pdfPassword}
                  onChange={(e) => setPdfPassword(e.target.value)}
                  placeholder="Enter PDF statement password (e.g. DOB/Customer ID)"
                  className="flex-1 rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 text-on-surface focus:outline-none"
                />
                <button
                  type="button"
                  disabled={busy || !pdfPassword}
                  onClick={() => void runPreview(file, accountId, pdfPassword)}
                  className="rounded-lg bg-secondary px-3 py-1.5 font-semibold text-surface disabled:opacity-40"
                >
                  Unlock PDF
                </button>
              </div>
            )}

            {busy && (
              <p className="font-mono text-[11px] text-secondary">
                Parsing statement &amp; running TF-IDF + LogisticRegression classifier...
              </p>
            )}

            {preview && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.08] bg-surface-container-lowest px-3.5 py-2 font-mono text-[11px]">
                <span className="text-secondary">Detected: {preview.detected_format}</span>
                <span className="text-on-surface-variant">
                  {rows.length} parsed · {preview.duplicate_count} duplicates · {preview.skipped_count} skipped
                </span>
              </div>
            )}

            {rows.length > 0 && (
              <div className="max-h-72 overflow-y-auto rounded-xl border border-white/[0.08] bg-surface-container-lowest">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/[0.08] font-mono text-[10px] uppercase text-on-surface-variant">
                    <tr>
                      <th className="p-2.5">Import</th>
                      <th className="p-2.5">Date</th>
                      <th className="p-2.5">Merchant / Ref</th>
                      <th className="p-2.5">Category (Editable)</th>
                      <th className="p-2.5 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {rows.map((row, i) => (
                      <tr key={`${row.dedup_hash}-${i}`} className={row.is_duplicate ? "opacity-60" : ""}>
                        <td className="p-2.5">
                          <input
                            type="checkbox"
                            checked={row.selected}
                            onChange={(e) => {
                              const checked = e.target.checked;
                              setRows((prev) =>
                                prev.map((item, idx) => (idx === i ? { ...item, selected: checked } : item))
                              );
                            }}
                          />
                        </td>
                        <td className="p-2.5 font-mono text-[11px] text-on-surface-variant">
                          {row.tx_date}
                        </td>
                        <td className="p-2.5">
                          <div className="flex items-center gap-1.5">
                            <span className="font-medium text-on-surface">{row.merchant}</span>
                            {row.is_duplicate && (
                              <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">
                                DUP
                              </span>
                            )}
                          </div>
                          {row.reference_id && (
                            <p className="font-mono text-[10px] text-outline">Ref: {row.reference_id}</p>
                          )}
                        </td>
                        <td className="p-2.5">
                          <div className="flex items-center gap-1.5">
                            <select
                              value={row.edited_category}
                              onChange={(e) => {
                                const nextCat = e.target.value;
                                setRows((prev) =>
                                  prev.map((item, idx) =>
                                    idx === i ? { ...item, edited_category: nextCat } : item
                                  )
                                );
                              }}
                              className="rounded border border-white/[0.1] bg-surface-container px-2 py-1 text-[11px] text-on-surface"
                            >
                              {CATEGORIES.map((c) => (
                                <option key={c} value={c}>
                                  {c}
                                </option>
                              ))}
                            </select>
                            <span className="inline-flex items-center gap-0.5 font-mono text-[10px] text-secondary">
                              <Sparkles className="h-2.5 w-2.5" />
                              {Math.round(row.confidence * 100)}%
                            </span>
                          </div>
                        </td>
                        <td
                          className={`p-2.5 text-right font-mono ${
                            row.amount >= 0 ? "text-primary" : "text-rose-400"
                          }`}
                        >
                          {formatCurrencyExact(row.amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {error && <p className="text-rose-400">{error}</p>}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-lg border border-white/[0.12] px-4 py-2 text-on-surface-variant"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={selectedCount === 0 || busy}
                onClick={() => void handleConfirmImport()}
                className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-40"
              >
                Confirm Import ({selectedCount} rows)
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
