"use client";

import { Cpu, X } from "lucide-react";
import { formatCurrencyExact } from "@/lib/format";
import type { MLInsightsResponse } from "@/lib/types";

interface MlDiagnosticsModalProps {
  open: boolean;
  onClose: () => void;
  ml: MLInsightsResponse | null;
}

export function MlDiagnosticsModal({ open, onClose, ml }: MlDiagnosticsModalProps) {
  if (!open || !ml) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl rounded-2xl border border-white/[0.12] bg-surface-container-low p-6 shadow-2xl">
        <div className="mb-5 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-secondary/15 p-2 text-secondary">
              <Cpu className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-on-surface">
                ML Model Observatory &amp; Walk-Forward Benchmarks
              </h3>
              <p className="text-xs text-on-surface-variant">
                Time-based validation metrics comparing 3 Scikit-learn regressors + KMeans personas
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

        <div className="space-y-5 text-xs">
          <div className="overflow-hidden rounded-xl border border-white/[0.08] bg-surface-container-lowest">
            <table className="w-full text-left">
              <thead className="border-b border-white/[0.08] font-mono text-[10px] uppercase text-on-surface-variant">
                <tr>
                  <th className="p-3">Algorithm</th>
                  <th className="p-3 text-right">Backtest MAE</th>
                  <th className="p-3 text-right">Backtest RMSE</th>
                  <th className="p-3 text-right">R² Score</th>
                  <th className="p-3 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05] font-mono">
                {ml.model_benchmarks.map((b) => (
                  <tr key={b.model_name} className={b.is_selected ? "bg-primary/5" : ""}>
                    <td className="p-3 font-sans font-medium text-on-surface">
                      {b.model_name}
                    </td>
                    <td className="p-3 text-right text-on-surface">
                      {formatCurrencyExact(b.mae)}
                    </td>
                    <td className="p-3 text-right text-on-surface-variant">
                      {formatCurrencyExact(b.rmse)}
                    </td>
                    <td className="p-3 text-right text-secondary">
                      {b.status === "insufficient_history" ? "N/A" : b.r2_score.toFixed(2)}
                    </td>
                    <td className="p-3 text-right">
                      {b.status === "insufficient_history" ? (
                        <span className="text-outline">Short history</span>
                      ) : b.is_selected ? (
                        <span className="rounded-full bg-primary/15 px-2 py-0.5 text-[10px] font-semibold text-primary">
                          Selected Winner
                        </span>
                      ) : (
                        <span className="text-outline">Evaluated</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-white/[0.07] bg-surface-container-lowest p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                KMeans Spending Persona
              </p>
              <p className="mt-1 text-sm font-semibold text-primary">
                {ml.behavior_clusters.current_persona_cluster}
              </p>
              <p className="mt-1 leading-relaxed text-on-surface-variant">
                {ml.behavior_clusters.cluster_description}
              </p>
            </div>

            <div className="rounded-xl border border-white/[0.07] bg-surface-container-lowest p-4">
              <p className="font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                Active Algorithms Running
              </p>
              <ul className="mt-2 space-y-1 text-on-surface-variant">
                <li>• <strong className="text-on-surface">Categorizer:</strong> TF-IDF + LogisticRegression</li>
                <li>• <strong className="text-on-surface">Forecaster:</strong> {ml.selected_model}</li>
                <li>• <strong className="text-on-surface">Anomalies:</strong> IsolationForest + MAD Z-Score</li>
                <li>• <strong className="text-on-surface">Regimes &amp; Sim:</strong> KMeans + 1,000-path Monte Carlo</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
