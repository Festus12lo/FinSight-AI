"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, EyeOff, X } from "lucide-react";
import { updateAlertStatus } from "@/lib/api";
import { formatCurrencyExact } from "@/lib/format";
import type { AlertItem } from "@/lib/types";

interface AnomalyDetailModalProps {
  alert: AlertItem | null;
  onClose: () => void;
  onUpdated: () => void;
}

export function AnomalyDetailModal({
  alert,
  onClose,
  onUpdated,
}: AnomalyDetailModalProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!alert) return null;

  async function handleAction(status: "legitimate" | "dismissed" | "open") {
    if (!alert) return;
    setBusy(true);
    setError("");
    try {
      await updateAlertStatus(alert.id, status);
      onUpdated();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-2xl border border-amber-500/30 bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-amber-500/15 p-2 text-amber-400">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-on-surface">
                Unusual Spend Review
              </h3>
              <p className="font-mono text-[10px] uppercase text-amber-300">
                IsolationForest Score: {alert.severity_score.toFixed(1)} / 100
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
          <div className="rounded-xl border border-white/[0.08] bg-surface-container-lowest p-4">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-on-surface">
                {alert.merchant ?? "Transaction"}
              </span>
              {alert.amount !== null && alert.amount !== undefined && (
                <span className="font-mono text-sm font-semibold text-rose-400">
                  {formatCurrencyExact(alert.amount)}
                </span>
              )}
            </div>
            <p className="mt-1 font-mono text-[11px] text-on-surface-variant">
              {alert.tx_date} · {alert.category} · {alert.payment_method ?? "UPI"}
            </p>
            <p className="mt-3 leading-relaxed text-on-surface">{alert.reason}</p>
          </div>

          <p className="text-[11px] leading-relaxed text-on-surface-variant">
            Note: An unusual transaction is flagged statistically compared to your personal median
            and does not automatically imply fraud.
          </p>

          {error && <p className="text-xs text-rose-400">{error}</p>}

          <div className="flex flex-wrap justify-end gap-2 pt-1">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleAction("dismissed")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] px-3 py-2 text-on-surface-variant hover:bg-surface-container"
            >
              <EyeOff className="h-3.5 w-3.5" />
              Dismiss
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleAction("legitimate")}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary-container px-4 py-2 font-semibold text-on-primary hover:bg-primary"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Mark Legitimate
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
