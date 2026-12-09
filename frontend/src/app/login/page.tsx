"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { GraduationCap, Landmark, Sparkles, Wallet } from "lucide-react";
import { fetchAuthConfig, loginUser, loginWithDemo, registerUser } from "@/lib/api";
import type { PersonaType } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [persona, setPersona] = useState<PersonaType>("student_1000");
  const [allowance, setAllowance] = useState("1000");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [demoEnabled, setDemoEnabled] = useState(true);

  useEffect(() => {
    void fetchAuthConfig()
      .then((cfg) => setDemoEnabled(cfg.enable_demo_mode))
      .catch(() => setDemoEnabled(true));
  }, []);

  async function handleDemo(profile: "student_1000" | "student_500" | "salaried") {
    setBusy(true);
    setError("");
    try {
      await loginWithDemo(profile);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") {
        await loginUser(email, password);
      } else {
        await registerUser({
          name,
          email,
          password,
          persona_type: persona,
          monthly_income_target: Number(allowance) || 1000,
        });
      }
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface px-4 py-10">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-surface-container-high text-primary">
            <Sparkles className="h-5 w-5" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-on-surface">
            FinSight<span className="ml-1 text-primary">AI</span>
          </h1>
          <p className="mt-1 text-xs text-on-surface-variant">
            AI-Powered Personal Financial Intelligence · India Edition (INR)
          </p>
        </div>

        {/* 1-Click Demo Personas */}
        {demoEnabled && (
        <div className="rounded-2xl border border-white/[0.08] bg-surface-container-low p-5">
          <p className="mb-3 font-mono text-[10px] uppercase tracking-widest text-secondary">
            Instant Demo Profiles (No Sign-Up Needed)
          </p>
          <div className="grid grid-cols-1 gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleDemo("student_1000")}
              className="flex items-center justify-between rounded-xl border border-white/[0.07] bg-surface-container-lowest px-4 py-3 text-left transition hover:border-primary/50 hover:bg-surface-container"
            >
              <div className="flex items-center gap-3">
                <GraduationCap className="h-4 w-4 text-primary" />
                <div>
                  <p className="text-xs font-semibold text-on-surface">
                    Student Pocket Money (₹1,000/mo)
                  </p>
                  <p className="text-[11px] text-on-surface-variant">
                    Daily safe spend, chai/canteen UPI leaks &amp; micro-goals
                  </p>
                </div>
              </div>
              <span className="font-mono text-[11px] text-primary">Try →</span>
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void handleDemo("student_500")}
              className="flex items-center justify-between rounded-xl border border-white/[0.07] bg-surface-container-lowest px-4 py-3 text-left transition hover:border-secondary/50 hover:bg-surface-container"
            >
              <div className="flex items-center gap-3">
                <Wallet className="h-4 w-4 text-secondary" />
                <div>
                  <p className="text-xs font-semibold text-on-surface">
                    Micro-Budget Student (₹500/mo)
                  </p>
                  <p className="text-[11px] text-on-surface-variant">
                    Tight allowance burn-down &amp; anomaly protection
                  </p>
                </div>
              </div>
              <span className="font-mono text-[11px] text-secondary">Try →</span>
            </button>

            <button
              type="button"
              disabled={busy}
              onClick={() => void handleDemo("salaried")}
              className="flex items-center justify-between rounded-xl border border-white/[0.07] bg-surface-container-lowest px-4 py-3 text-left transition hover:border-tertiary/50 hover:bg-surface-container"
            >
              <div className="flex items-center gap-3">
                <Landmark className="h-4 w-4 text-tertiary" />
                <div>
                  <p className="text-xs font-semibold text-on-surface">
                    Salaried Earner (₹1.65L/mo)
                  </p>
                  <p className="text-[11px] text-on-surface-variant">
                    HDFC/Zerodha portfolio, SIPs, 80C &amp; ML forecasts
                  </p>
                </div>
              </div>
              <span className="font-mono text-[11px] text-tertiary">Try →</span>
            </button>
          </div>
        </div>
        )}

        {/* Standard Register / Sign In */}
        <div className="rounded-2xl border border-white/[0.08] bg-surface-container-low p-6">
          <div className="mb-4 grid grid-cols-2 rounded-lg bg-surface-container-lowest p-1 text-xs">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`rounded-md py-1.5 font-medium transition ${
                mode === "login" ? "bg-surface-container-high text-primary" : "text-on-surface-variant"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`rounded-md py-1.5 font-medium transition ${
                mode === "register" ? "bg-surface-container-high text-primary" : "text-on-surface-variant"
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3 text-xs">
            {mode === "register" && (
              <>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3.5 py-2.5 text-on-surface focus:border-secondary focus:outline-none"
                />
                <div className="grid grid-cols-2 gap-2.5">
                  <select
                    value={persona}
                    onChange={(e) => {
                      const val = e.target.value as PersonaType;
                      setPersona(val);
                      if (val === "student_500") setAllowance("500");
                      if (val === "student_1000") setAllowance("1000");
                      if (val === "salaried") setAllowance("50000");
                    }}
                    className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 text-on-surface"
                  >
                    <option value="student_1000">Student</option>
                    <option value="student_500">Micro-Budget Student</option>
                    <option value="salaried">Salaried / Freelancer</option>
                    <option value="custom">Custom</option>
                  </select>
                  <input
                    type="number"
                    value={allowance}
                    onChange={(e) => setAllowance(e.target.value)}
                    placeholder="Monthly ₹"
                    className="rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3 py-2 font-mono text-on-surface"
                  />
                </div>
              </>
            )}

            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email address"
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3.5 py-2.5 text-on-surface focus:border-secondary focus:outline-none"
            />
            <input
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "Password (min 8 characters)" : "Password"}
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-lowest px-3.5 py-2.5 text-on-surface focus:border-secondary focus:outline-none"
            />

            {error && <p className="text-rose-400">{error}</p>}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-lg bg-primary-container py-2.5 font-semibold text-on-primary transition hover:bg-primary disabled:opacity-50"
            >
              {busy ? "Please wait..." : mode === "login" ? "Sign In" : "Create Isolated Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
