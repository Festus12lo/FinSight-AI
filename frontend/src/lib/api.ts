import { clearAuthSession, getToken, setAuthSession } from "./auth";
import type {
  Account,
  AIChatMessage,
  AIChatResponse,
  AIInsightsResponse,
  AlertItem,
  AuthTokenResponse,
  BudgetGoal,
  CategoryPredictResponse,
  CSVImportResponse,
  CSVPreviewResponse,
  DashboardResponse,
  InvestmentHolding,
  MLInsightsResponse,
  PersonaType,
  RecurringRule,
  RecurringSummary,
  SavingsGoal,
  SipPlan,
  SipSimulateResponse,
  StatementPreviewResponse,
  TaxSummary,
  Transaction,
  TransactionPage,
  User,
  WealthSummary,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function apiFetch<T>(
  path: string,
  init?: RequestInit,
  requireAuth = true
): Promise<T> {
  const token = getToken();
  const headers = new Headers(init?.headers);
  if (requireAuth && token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (res.status === 401 && requireAuth) {
    clearAuthSession();
    throw new Error("UNAUTHORIZED");
  }

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(text || `API error ${res.status}`);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

// --- Auth ---

export async function loginWithDemo(
  profile: "student_1000" | "student_500" | "salaried"
): Promise<AuthTokenResponse> {
  const res = await apiFetch<AuthTokenResponse>(
    "/auth/demo-login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile }),
    },
    false
  );
  setAuthSession(res.access_token, res.user);
  return res;
}

export async function loginUser(
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  const res = await apiFetch<AuthTokenResponse>(
    "/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    },
    false
  );
  setAuthSession(res.access_token, res.user);
  return res;
}

export async function registerUser(payload: {
  name: string;
  email: string;
  password: string;
  persona_type: PersonaType;
  monthly_income_target: number;
}): Promise<AuthTokenResponse> {
  const res = await apiFetch<AuthTokenResponse>(
    "/auth/register",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    false
  );
  setAuthSession(res.access_token, res.user);
  return res;
}

export function fetchMe(): Promise<User> {
  return apiFetch<User>("/auth/me");
}

export function fetchAuthConfig(): Promise<{ enable_demo_mode: boolean }> {
  return apiFetch<{ enable_demo_mode: boolean }>("/auth/config", undefined, false);
}

export function updateMyProfile(payload: Partial<{
  name: string;
  persona_type: PersonaType;
  monthly_income_target: number;
}>): Promise<User> {
  return apiFetch<User>("/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function createAccount(payload: {
  name: string;
  account_type: Account["account_type"];
  institution: string;
  currency?: string;
  balance: number;
}): Promise<Account> {
  return apiFetch<Account>("/accounts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ currency: "INR", ...payload }),
  });
}

// --- Dashboard & ML ---

export function fetchDashboard(params: {
  months: number;
  forecastMonths?: number;
  accountId?: number | null;
}): Promise<DashboardResponse> {
  const sp = new URLSearchParams({
    months: String(params.months),
    forecast_months: String(params.forecastMonths ?? 4),
  });
  if (params.accountId) sp.set("account_id", String(params.accountId));
  return apiFetch<DashboardResponse>(`/dashboard?${sp.toString()}`);
}

export function fetchMLInsights(accountId?: number | null): Promise<MLInsightsResponse> {
  const suffix = accountId ? `?account_id=${accountId}` : "";
  return apiFetch<MLInsightsResponse>(`/ml/insights${suffix}`);
}

export function predictCategoryML(payload: {
  merchant: string;
  description: string;
  amount: number;
  payment_method: string;
}): Promise<CategoryPredictResponse> {
  return apiFetch<CategoryPredictResponse>("/ml/predict-category", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function simulateSipML(payload: {
  initial_corpus: number;
  monthly_contribution: number;
  annual_step_up_pct: number;
  years: number;
  expected_cagr_pct: number;
}): Promise<SipSimulateResponse> {
  return apiFetch<SipSimulateResponse>("/ml/simulate-sip", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateAlertStatus(
  alertId: number,
  status: "open" | "legitimate" | "dismissed"
): Promise<AlertItem> {
  return apiFetch<AlertItem>(`/alerts/${alertId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
}

// --- Transactions ---

export function fetchTransactions(params: {
  search?: string;
  category?: string | null;
  accountId?: number | null;
  paymentMethod?: string | null;
  limit?: number;
  offset?: number;
}): Promise<TransactionPage> {
  const sp = new URLSearchParams({
    limit: String(params.limit ?? 15),
    offset: String(params.offset ?? 0),
  });
  if (params.search?.trim()) sp.set("search", params.search.trim());
  if (params.category) sp.set("category", params.category);
  if (params.accountId) sp.set("account_id", String(params.accountId));
  if (params.paymentMethod) sp.set("payment_method", params.paymentMethod);
  return apiFetch<TransactionPage>(`/transactions?${sp.toString()}`);
}

export function createTransaction(payload: {
  account_id: number;
  tx_date: string;
  merchant: string;
  description: string;
  amount: number;
  category: string;
  tx_type: "income" | "expense" | "sip_goal";
  payment_method: string;
  is_recurring: boolean;
  split_status?: "owed_to_me" | "i_owe" | "settled" | null;
  split_counterparty?: string | null;
}): Promise<Transaction> {
  return apiFetch<Transaction>("/transactions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateAccount(
  accountId: number,
  payload: Partial<{
    name: string;
    account_type: Account["account_type"];
    institution: string;
    currency: string;
    balance: number;
  }>
): Promise<Account> {
  return apiFetch<Account>(`/accounts/${accountId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteAccount(accountId: number): Promise<void> {
  return apiFetch<void>(`/accounts/${accountId}`, { method: "DELETE" });
}

export function createTransfer(payload: {
  from_account_id: number;
  to_account_id: number;
  amount: number;
  tx_date: string;
  description?: string;
  payment_method?: string;
}): Promise<{
  transfer_group_id: string;
  outflow_transaction: Transaction;
  inflow_transaction: Transaction;
}> {
  return apiFetch("/transfers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateTransaction(
  txId: number,
  payload: Partial<{
    account_id: number;
    tx_date: string;
    merchant: string;
    description: string;
    amount: number;
    category: string;
    tx_type: "income" | "expense" | "sip_goal" | "transfer";
    payment_method: string;
    is_recurring: boolean;
    split_status: "owed_to_me" | "i_owe" | "settled" | null;
    split_counterparty: string | null;
  }>
): Promise<Transaction> {
  return apiFetch<Transaction>(`/transactions/${txId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteTransaction(txId: number): Promise<void> {
  return apiFetch<void>(`/transactions/${txId}`, { method: "DELETE" });
}

export function previewCsvImport(file: File): Promise<CSVPreviewResponse> {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<CSVPreviewResponse>("/transactions/import-csv/preview", {
    method: "POST",
    body: form,
  });
}

export function importTransactionsCsv(
  accountId: number,
  file: File
): Promise<CSVImportResponse> {
  const form = new FormData();
  form.append("account_id", String(accountId));
  form.append("file", file);
  return apiFetch<CSVImportResponse>("/transactions/import-csv", {
    method: "POST",
    body: form,
  });
}

export function previewStatementImport(
  accountId: number,
  file: File,
  pdfPassword?: string
): Promise<StatementPreviewResponse> {
  const form = new FormData();
  form.append("account_id", String(accountId));
  form.append("file", file);
  if (pdfPassword) form.append("pdf_password", pdfPassword);
  return apiFetch<StatementPreviewResponse>("/transactions/import/preview", {
    method: "POST",
    body: form,
  });
}

export function confirmStatementImport(payload: {
  account_id: number;
  skip_duplicates: boolean;
  rows: Array<{
    tx_date: string;
    merchant: string;
    description: string;
    amount: number;
    category: string;
    tx_type: "income" | "expense" | "sip_goal" | "transfer";
    payment_method: string;
    reference_id?: string | null;
    dedup_hash?: string | null;
    is_recurring?: boolean;
  }>;
}): Promise<CSVImportResponse> {
  return apiFetch<CSVImportResponse>("/transactions/import/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// --- Budgets, Goals & Reports ---

export function fetchBudgets(): Promise<BudgetGoal[]> {
  return apiFetch<BudgetGoal[]>("/budgets");
}

export function upsertBudget(category: string, monthly_limit: number): Promise<BudgetGoal> {
  return apiFetch<BudgetGoal>("/budgets", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category, monthly_limit }),
  });
}

export function applyBudgetRecommendations(): Promise<BudgetGoal[]> {
  return apiFetch<BudgetGoal[]>("/budgets/apply-recommendations", {
    method: "POST",
  });
}

export function fetchGoals(): Promise<SavingsGoal[]> {
  return apiFetch<SavingsGoal[]>("/goals");
}

export function createGoal(payload: {
  title: string;
  target_amount: number;
  current_amount: number;
  monthly_contribution: number;
  target_date?: string | null;
}): Promise<SavingsGoal> {
  return apiFetch<SavingsGoal>("/goals", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateGoal(
  goalId: number,
  payload: Partial<{
    title: string;
    target_amount: number;
    current_amount: number;
    monthly_contribution: number;
  }>
): Promise<SavingsGoal> {
  return apiFetch<SavingsGoal>(`/goals/${goalId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteGoal(goalId: number): Promise<void> {
  return apiFetch<void>(`/goals/${goalId}`, { method: "DELETE" });
}

export async function downloadReport(format: "pdf" | "csv", months = 12): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/v1/reports/export?format=${format}&months=${months}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `finsight-report.${format}`;
  a.click();
  URL.revokeObjectURL(url);
}

// --- AI Copilot ---

export function fetchAIInsights(accountId?: number | null): Promise<AIInsightsResponse> {
  const suffix = accountId ? `?account_id=${accountId}` : "";
  return apiFetch<AIInsightsResponse>(`/ai/insights${suffix}`);
}

export function sendAIChat(
  question: string,
  history: AIChatMessage[]
): Promise<AIChatResponse> {
  return apiFetch<AIChatResponse>("/ai/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });
}

export function resetDemoData(
  profile?: "student_1000" | "student_500" | "salaried"
): Promise<{ status: string; profile: string; message: string }> {
  const suffix = profile ? `?profile=${profile}` : "";
  return apiFetch<{ status: string; profile: string; message: string }>(
    `/demo/reset${suffix}`,
    { method: "POST" }
  );
}

// --- Recurring Bills, EMIs & Subscriptions (Phase 2) ---

export function fetchRecurringSummary(): Promise<RecurringSummary> {
  return apiFetch<RecurringSummary>("/recurring");
}

export function createRecurringRule(payload: {
  account_id: number;
  merchant: string;
  category: string;
  amount: number;
  cadence: RecurringRule["cadence"];
  next_due_date: string;
  autopay_rail: string;
  is_emi: boolean;
}): Promise<RecurringRule> {
  return apiFetch<RecurringRule>("/recurring", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateRecurringRule(
  ruleId: number,
  payload: Partial<{
    amount: number;
    cadence: RecurringRule["cadence"];
    next_due_date: string;
    is_emi: boolean;
    status: RecurringRule["status"];
  }>
): Promise<RecurringRule> {
  return apiFetch<RecurringRule>(`/recurring/${ruleId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteRecurringRule(ruleId: number): Promise<void> {
  return apiFetch<void>(`/recurring/${ruleId}`, { method: "DELETE" });
}

export function detectRecurringRules(): Promise<RecurringSummary> {
  return apiFetch<RecurringSummary>("/recurring/detect", { method: "POST" });
}

export function markRecurringPaid(ruleId: number): Promise<RecurringRule> {
  return apiFetch<RecurringRule>(`/recurring/${ruleId}/mark-paid`, { method: "POST" });
}

// --- Wealth, SIP Holdings & Tax Planner (Phase 3) ---

export function fetchWealthSummary(): Promise<WealthSummary> {
  return apiFetch<WealthSummary>("/wealth/summary");
}

export function createHolding(payload: {
  account_id: number;
  name: string;
  symbol_or_scheme?: string;
  asset_class: InvestmentHolding["asset_class"];
  units?: number;
  avg_buy_price?: number;
  current_price?: number;
  invested_amount: number;
  current_value: number;
  is_80c_eligible: boolean;
}): Promise<InvestmentHolding> {
  return apiFetch<InvestmentHolding>("/wealth/holdings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteHolding(holdingId: number): Promise<void> {
  return apiFetch<void>(`/wealth/holdings/${holdingId}`, { method: "DELETE" });
}

export function createSipPlan(payload: {
  account_id: number;
  holding_id?: number | null;
  fund_name: string;
  monthly_amount: number;
  sip_day: number;
  annual_step_up_pct: number;
  is_80c_eligible: boolean;
}): Promise<SipPlan> {
  return apiFetch<SipPlan>("/wealth/sips", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateSipPlan(
  sipId: number,
  payload: Partial<{ status: "active" | "paused"; monthly_amount: number }>
): Promise<SipPlan> {
  return apiFetch<SipPlan>(`/wealth/sips/${sipId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteSipPlan(sipId: number): Promise<void> {
  return apiFetch<void>(`/wealth/sips/${sipId}`, { method: "DELETE" });
}

export function fetchTaxSummary(financialYear = "2026-27"): Promise<TaxSummary> {
  return apiFetch<TaxSummary>(`/tax/summary?financial_year=${encodeURIComponent(financialYear)}`);
}

export function saveTaxSummary(payload: {
  financial_year: string;
  annual_gross_income: number;
  regime_preference: "auto" | "new" | "old";
  hra_exemption: number;
  section_80c_manual: number;
  section_80ccd1b_nps: number;
  section_80d_health: number;
  home_loan_interest_24b: number;
}): Promise<TaxSummary> {
  return apiFetch<TaxSummary>("/tax/summary", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
