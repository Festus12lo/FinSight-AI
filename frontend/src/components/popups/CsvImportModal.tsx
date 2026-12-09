"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Sparkles, Upload, X } from "lucide-react";
import { importTransactionsCsv, previewCsvImport } from "@/lib/api";
import { formatCurrencyExact } from "@/lib/format";
import type { Account, CSVImportResponse, CSVPreviewResponse } from "@/lib/types";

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
  const [preview, setPreview] = useState<CSVPreviewResponse | null>(null);
  const [result, setResult] = useState<CSVImportResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (open && accounts.length > 0 && !accounts.some((a) => a.id === accountId)) {
      setAccountId(accounts[0].id);
    }
  }, [open, accounts, accountId]);

  if (!open) return null;

  async function handleFileSelect(selected: File | null) {
    setFile(selected);
    setPreview(null);
    setResult(null);
    setError("");
    if (!selected) return;

    setBusy(true);
    try {
      const prev = await previewCsvImport(selected);
      setPreview(prev);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to parse CSV.");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmImport() {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const res = await importTransactionsCsv(accountId, file);
      setResult(res);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV import failed.");
    } finally {
      setBusy(false);
    }
  }

  function resetAndClose() {
    setFile(null);
    setPreview(null);
    setResult(null);
    setError("");
    onClose();
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-on-surface">
              2-Step ML Statement CSV Import
            </h3>
            <p className="text-xs text-on-surface-variant">
              Upload bank/UPI CSV → preview TF-IDF + LogisticRegression categories → confirm import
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
                Successfully imported <strong>{result.imported_count}</strong> transactions (
                {result.skipped_count} skipped).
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
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.2] bg-surface-container-lowest px-4 py-2 hover:border-secondary/60">
                <Upload className="h-4 w-4 text-secondary" />
                <span className="truncate font-medium text-on-surface">
                  {file ? file.name : "Select .csv file"}
                </span>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => void handleFileSelect(e.target.files?.[0] ?? null)}
                  className="hidden"
                />
              </label>
            </div>

            {busy && (
              <p className="font-mono text-[11px] text-secondary">
                Running TF-IDF + LogisticRegression classifier on CSV rows...
              </p>
            )}

            {preview && preview.rows.length > 0 && (
              <div className="max-h-64 overflow-y-auto rounded-xl border border-white/[0.08] bg-surface-container-lowest">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/[0.08] font-mono text-[10px] uppercase text-on-surface-variant">
                    <tr>
                      <th className="p-2.5">Date</th>
                      <th className="p-2.5">Merchant</th>
                      <th className="p-2.5">ML Category</th>
                      <th className="p-2.5 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {preview.rows.map((row, i) => (
                      <tr key={i}>
                        <td className="p-2.5 font-mono text-[11px] text-on-surface-variant">
                          {row.tx_date}
                        </td>
                        <td className="p-2.5 text-on-surface">{row.merchant}</td>
                        <td className="p-2.5">
                          <span className="inline-flex items-center gap-1 rounded bg-secondary/15 px-2 py-0.5 font-mono text-[10px] text-secondary">
                            <Sparkles className="h-2.5 w-2.5" />
                            {row.predicted_category} · {Math.round(row.confidence * 100)}%
                          </span>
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
                disabled={!preview || preview.rows.length === 0 || busy}
                onClick={() => void handleConfirmImport()}
                className="rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary disabled:opacity-40"
              >
                Confirm Import ({preview?.rows.length ?? 0} rows)
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
