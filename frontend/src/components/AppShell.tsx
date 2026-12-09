"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LogOut, Plus, Sparkles, UserCheck } from "lucide-react";
import { CopilotDrawer } from "@/components/popups/CopilotDrawer";
import { loginWithDemo } from "@/lib/api";
import { clearAuthSession, getToken } from "@/lib/auth";
import type { AIInsightsResponse, User } from "@/lib/types";

interface AppShellProps {
  user: User | null;
  isStudentMode: boolean;
  insightsData: AIInsightsResponse | null;
  onQuickAdd?: () => void;
  onPersonaChanged?: () => void;
  children: React.ReactNode;
}

export function AppShell({
  user,
  isStudentMode,
  insightsData,
  onQuickAdd,
  onPersonaChanged,
  children,
}: AppShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [personaMenuOpen, setPersonaMenuOpen] = useState(false);
  const [switching, setSwitching] = useState(false);

  useEffect(() => {
    if (!getToken() && pathname !== "/login") {
      router.replace("/login");
    }
  }, [pathname, router]);

  const navItems = [
    { href: "/", label: "Overview" },
    { href: "/predictions", label: isStudentMode ? "Burn & ML" : "Predictions & ML" },
    { href: "/budgets", label: isStudentMode ? "Budgets & Jars" : "Budgets & Bills" },
    { href: "/wealth", label: "Wealth & Tax" },
    { href: "/ledger", label: "Ledger & UPI" },
  ];

  async function handleSwitchPersona(profile: "student_1000" | "student_500" | "salaried") {
    setSwitching(true);
    try {
      await loginWithDemo(profile);
      setPersonaMenuOpen(false);
      if (onPersonaChanged) {
        onPersonaChanged();
      } else {
        window.location.reload();
      }
    } finally {
      setSwitching(false);
    }
  }

  function handleLogout() {
    clearAuthSession();
    router.push("/login");
  }

  return (
    <div className="min-h-screen bg-surface text-on-surface">
      <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-surface/85 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-8">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-surface-container-high text-primary">
                <Sparkles className="h-4 w-4" />
              </div>
              <span className="text-base font-semibold tracking-tight text-on-surface">
                FinSight<span className="ml-1 text-primary">AI</span>
              </span>
            </Link>

            <nav className="hidden items-center gap-1 md:flex">
              {navItems.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`rounded-lg px-3 py-1.5 text-xs transition ${
                      active
                        ? "bg-surface-container-high font-medium text-primary"
                        : "text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            {/* Persona / Profile Switcher Pill */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setPersonaMenuOpen((prev) => !prev)}
                className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.1] bg-surface-container-lowest px-3 py-1.5 font-mono text-[11px] text-on-surface transition hover:border-secondary/60"
              >
                <UserCheck className="h-3.5 w-3.5 text-primary" />
                <span className="hidden sm:inline">
                  {user?.persona_type === "student_500"
                    ? "Student · ₹500"
                    : user?.persona_type === "student_1000"
                    ? "Student · ₹1k"
                    : user?.persona_type === "salaried"
                    ? "Salaried · ₹1.65L"
                    : user?.name.split(" ")[0] ?? "Profile"}
                </span>
              </button>

              {personaMenuOpen && (
                <div className="absolute right-0 mt-2 w-60 rounded-xl border border-white/[0.12] bg-surface-container-low p-2 shadow-2xl">
                  <p className="px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-on-surface-variant">
                    Switch Demo Persona
                  </p>
                  <button
                    type="button"
                    disabled={switching}
                    onClick={() => void handleSwitchPersona("student_1000")}
                    className="block w-full rounded-lg px-2.5 py-2 text-left text-xs text-on-surface hover:bg-surface-container-high"
                  >
                    Student Allowance (₹1,000/mo)
                  </button>
                  <button
                    type="button"
                    disabled={switching}
                    onClick={() => void handleSwitchPersona("student_500")}
                    className="block w-full rounded-lg px-2.5 py-2 text-left text-xs text-on-surface hover:bg-surface-container-high"
                  >
                    Micro-Budget Student (₹500/mo)
                  </button>
                  <button
                    type="button"
                    disabled={switching}
                    onClick={() => void handleSwitchPersona("salaried")}
                    className="block w-full rounded-lg px-2.5 py-2 text-left text-xs text-on-surface hover:bg-surface-container-high"
                  >
                    Salaried Earner (₹1.65L/mo)
                  </button>
                  <div className="my-1 border-t border-white/[0.08]" />
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs text-rose-300 hover:bg-rose-500/10"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign Out / Switch Account
                  </button>
                </div>
              )}
            </div>

            {onQuickAdd && (
              <button
                type="button"
                onClick={onQuickAdd}
                className="inline-flex items-center gap-1 rounded-lg bg-primary-container px-3 py-1.5 text-xs font-semibold text-on-primary transition hover:bg-primary"
              >
                <Plus className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Add</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setCopilotOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-secondary/35 bg-secondary/10 px-3 py-1.5 text-xs font-medium text-secondary transition hover:bg-secondary/20"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">AI Copilot</span>
            </button>
          </div>
        </div>

        {/* Mobile quick nav */}
        <div className="flex items-center gap-1 overflow-x-auto border-t border-white/[0.05] px-4 py-2 md:hidden">
          {navItems.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`shrink-0 rounded-full px-3 py-1 text-[11px] ${
                  active
                    ? "bg-surface-container-high font-medium text-primary"
                    : "text-on-surface-variant"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-8">{children}</main>

      <CopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        insightsData={insightsData}
        isStudentMode={isStudentMode}
      />
    </div>
  );
}
