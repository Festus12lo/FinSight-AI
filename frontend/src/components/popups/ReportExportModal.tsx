"use client";

import { useState } from "react";
import { Download, FileSpreadsheet, FileText, X } from "lucide-react";
import { downloadReport } from "@/lib/api";
import { formatCurrencyExact } from "@/lib/format";
import type { DashboardResponse, MLInsightsResponse } from "@/lib/types";

interface ReportExportModalProps {
  open: boolean;
  onClose: () => void;
  dashboard: DashboardResponse | null;
  ml: MLInsightsResponse | null;
}

export function ReportExportModal({
  open,
  onClose,
  dashboard,
  ml,
}: ReportExportModalProps) {
  const [downloading, setDownloading] = useState<"pdf" | "csv" | null>(null);
  const [error, setError] = useState("");

  if (!open || !dashboard) return null;

  async function handleDownload(fmt: "pdf" | "csv") {
    setDownloading(fmt);
    setError("");
    try {
      await downloadReport(fmt, 12);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-on-surface">
              Financial Reports &amp; Insights Export
            </h3>
            <p className="text-xs text-on-surface-variant">
              Download monthly summaries, category splits &amp; ML anomaly reports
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

        <div className="space-y-3 rounded-xl border border-white/[0.07] bg-surface-container-lowest p-4 text-xs">
          <div className="flex justify-between">
            <span className="text-on-surface-variant">Available Balance</span>
            <span className="font-mono font-semibold text-on-surface">
              {formatCurrencyExact(dashboard.kpis.available_liquid_balance)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-on-surface-variant">Monthly Income / Allowance</span>
            <span className="font-mono text-primary">
              {formatCurrencyExact(dashboard.kpis.monthly_income)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-on-surface-variant">Monthly Expenses</span>
            <span className="font-mono text-rose-400">
              {formatCurrencyExact(dashboard.kpis.monthly_expenses)}
            </span>
          </div>
          {ml && (
            <div className="flex justify-between border-t border-white/[0.06] pt-2">
              <span className="text-on-surface-variant">
                Next Month Forecast ({ml.selected_model})
              </span>
              <span className="font-mono text-secondary">
                {formatCurrencyExact(ml.predicted_next_month_expense)}
              </span>
            </div>
          )}
        </div>

        {error && <p className="mt-3 text-xs text-rose-400">{error}</p>}

        <div className="mt-5 grid grid-cols-2 gap-3 text-xs">
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void handleDownload("pdf")}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-primary-container px-4 py-2.5 font-semibold text-on-primary transition hover:bg-primary disabled:opacity-50"
          >
            <FileText className="h-4 w-4" />
            {downloading === "pdf" ? "Building PDF..." : "Download PDF"}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void handleDownload("csv")}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-white/[0.14] bg-surface-container px-4 py-2.5 font-medium text-on-surface transition hover:border-secondary/60 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4 text-secondary" />
            {downloading === "csv" ? "Exporting..." : "Download CSV"}
          </button>
        </div>
        <p className="mt-3 flex items-center justify-center gap-1 text-[11px] text-outline">
          <Download className="h-3 w-3" />
          Generated server-side from your isolated SQL &amp; ML records
        </p>
      </div>
    </div>
  );
}
