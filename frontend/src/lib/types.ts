export type PersonaType = "student_500" | "student_1000" | "salaried" | "custom";

export interface User {
  id: number;
  name: string;
  email: string;
  persona_type: PersonaType;
  monthly_income_target: number;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Account {
  id: number;
  name: string;
  account_type: "checking" | "savings" | "investment" | "credit_card" | "tax_vault";
  institution: string;
  currency: string;
  balance: number;
}

export interface Transaction {
  id: number;
  account_id: number;
  tx_date: string;
  merchant: string;
  description: string;
  amount: number;
  category: string;
  tx_type: "income" | "expense" | "sip_goal" | "transfer";
  payment_method: string;
  is_recurring: boolean;
  split_status?: "owed_to_me" | "i_owe" | "settled" | null;
  split_counterparty?: string | null;
  transfer_group_id?: string | null;
  reference_id?: string | null;
  source: string;
  account_name?: string | null;
}

export interface TransactionPage {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
}

export interface CategoryPredictResponse {
  category: string;
  confidence: number;
  method: "ml_tfidf_logreg" | "rule_fallback";
  top_signals: string[];
}

export interface CSVPreviewRow {
  tx_date: string;
  merchant: string;
  description: string;
  amount: number;
  payment_method: string;
  predicted_category: string;
  confidence: number;
  prediction_method: string;
}

export interface CSVPreviewResponse {
  rows: CSVPreviewRow[];
  skipped_count: number;
}

export interface CSVImportResponse {
  imported_count: number;
  skipped_count: number;
  duplicate_count?: number;
  categories_assigned: Record<string, number>;
  sample_transactions: Transaction[];
}

export interface StatementPreviewRow {
  tx_date: string;
  merchant: string;
  description: string;
  amount: number;
  tx_type: "income" | "expense" | "sip_goal" | "transfer";
  payment_method: string;
  predicted_category: string;
  confidence: number;
  prediction_method: string;
  reference_id?: string | null;
  dedup_hash: string;
  is_duplicate: boolean;
}

export interface StatementPreviewResponse {
  detected_format: string;
  rows: StatementPreviewRow[];
  skipped_count: number;
  duplicate_count: number;
}

export interface CashFlowPoint {
  month: string;
  label: string;
  income: number;
  expenses: number;
  net_cash_flow: number;
  savings_rate: number;
}

export interface WeeklyTrendPoint {
  week_label: string;
  expenses: number;
  income: number;
}

export interface PaymentRailBreakdown {
  payment_method: string;
  tx_count: number;
  total_spend: number;
  share_pct: number;
}

export interface ForecastPoint {
  month: string;
  label: string;
  projected_income: number;
  projected_expenses: number;
  base_net_flow: number;
  optimistic_net_flow: number;
  conservative_net_flow: number;
  projected_net_worth: number;
  is_forecast: boolean;
}

export interface NetWorthPoint {
  month: string;
  label: string;
  total_assets: number;
  total_liabilities: number;
  net_worth: number;
}

export interface CategorySpend {
  category: string;
  amount: number;
  share_pct: number;
  budget_limit: number | null;
  mom_change_pct: number | null;
}

export interface RecurringCharge {
  merchant: string;
  category: string;
  monthly_amount: number;
  occurrences: number;
}

export interface DashboardKPIs {
  is_student_mode: boolean;
  net_worth: number;
  available_liquid_balance: number;
  net_worth_mom_pct: number;
  total_assets: number;
  total_liabilities: number;
  monthly_income: number;
  monthly_expenses: number;
  monthly_net_cash_flow: number;
  cash_flow_mom_pct: number;
  savings_rate_pct: number;
  projected_90d_net_worth: number;
  daily_safe_spend: number;
  days_remaining_in_month: number;
  projected_depletion_day: number | null;
  emergency_runway_months: number;
  foir_pct: number;
  monthly_sip_total: number;
  upcoming_bills_30d?: number;
}

export interface DashboardResponse {
  user: User;
  kpis: DashboardKPIs;
  cash_flow: CashFlowPoint[];
  weekly_trend: WeeklyTrendPoint[];
  forecast: ForecastPoint[];
  net_worth_history: NetWorthPoint[];
  category_breakdown: CategorySpend[];
  payment_rails: PaymentRailBreakdown[];
  recurring_charges: RecurringCharge[];
  accounts: Account[];
}

export interface RecurringRule {
  id: number;
  account_id: number;
  merchant: string;
  category: string;
  amount: number;
  cadence: "weekly" | "monthly" | "quarterly" | "yearly";
  next_due_date: string;
  autopay_rail: string;
  is_emi: boolean;
  status: "active" | "paused" | "cancelled";
  account_name?: string | null;
  days_until_due: number;
  monthly_equivalent: number;
  last_matched_tx_id?: number | null;
}

export interface RecurringSummary {
  rules: RecurringRule[];
  upcoming_30d_total: number;
  monthly_committed_total: number;
  emi_monthly_total: number;
  subscription_monthly_total: number;
}

export interface MLModelBenchmark {
  model_name: string;
  mae: number;
  rmse: number;
  r2_score: number;
  is_selected: boolean;
  status?: "benchmarked" | "insufficient_history";
}

export interface CategoryForecastItem {
  category: string;
  last_month_actual: number;
  predicted_next_month: number;
  trend_direction: "rising" | "stable" | "falling";
}

export interface PredictedVsActualPoint {
  month: string;
  label: string;
  actual_expense: number | null;
  predicted_expense: number;
}

export interface DailyBurnPoint {
  day: number;
  cumulative_spend: number | null;
  safe_budget_line: number;
  projected_burn: number;
}

export interface AlertItem {
  id: number;
  transaction_id: number | null;
  alert_type: string;
  severity_score: number;
  reason: string;
  status: "open" | "legitimate" | "dismissed";
  merchant?: string | null;
  amount?: number | null;
  category?: string | null;
  tx_date?: string | null;
  payment_method?: string | null;
  created_at: string;
}

export interface UPIMicroLeakSummary {
  tx_count: number;
  total_amount: number;
  pct_of_monthly_inflow: number;
  top_merchants: Array<{ merchant: string; count: number; total: number }>;
}

export interface BehaviorClusterSummary {
  current_persona_cluster: string;
  cluster_description: string;
  clusters: Array<{ label: string; months: number; avg_savings_rate: number }>;
}

export interface BudgetRecommendationItem {
  category: string;
  current_limit: number | null;
  avg_monthly_spend: number;
  recommended_limit: number;
  potential_savings: number;
  rationale: string;
}

export interface MLInsightsResponse {
  selected_model: string;
  mae: number;
  rmse: number;
  model_benchmarks: MLModelBenchmark[];
  predicted_next_month_expense: number;
  predicted_vs_actual: PredictedVsActualPoint[];
  category_forecasts: CategoryForecastItem[];
  daily_burn_curve: DailyBurnPoint[];
  projected_month_end_balance: number;
  projected_depletion_day: number | null;
  anomalies: AlertItem[];
  upi_micro_leaks: UPIMicroLeakSummary;
  behavior_clusters: BehaviorClusterSummary;
  budget_recommendations: BudgetRecommendationItem[];
}

export interface BudgetGoal {
  id: number;
  category: string;
  monthly_limit: number;
  spent_current_month: number;
  utilization_pct: number;
}

export interface SavingsGoal {
  id: number;
  title: string;
  target_amount: number;
  current_amount: number;
  monthly_contribution: number;
  target_date: string | null;
  progress_pct: number;
  months_to_goal: number | null;
}

export interface SipSimulateResponse {
  final_invested: number;
  final_p10: number;
  final_p50: number;
  final_p90: number;
  series: Array<{
    year: number;
    total_invested: number;
    p10_corpus: number;
    p50_corpus: number;
    p90_corpus: number;
  }>;
}

export interface AIInsightItem {
  id: string;
  severity: "info" | "positive" | "warning";
  title: string;
  detail: string;
  metric?: string | null;
}

export interface AIInsightsResponse {
  provider_mode: "demo" | "gemini" | "openai";
  summary: string;
  insights: AIInsightItem[];
}

export interface AIChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface AIChatResponse {
  provider_mode: "demo" | "gemini" | "openai";
  answer: string;
  suggested_questions: string[];
  grounded_metrics: Record<string, string | number>;
}

export type AssetClass =
  | "equity_mf"
  | "elss"
  | "direct_equity"
  | "ppf"
  | "fd"
  | "gold"
  | "other";

export interface InvestmentHolding {
  id: number;
  account_id: number;
  name: string;
  symbol_or_scheme: string;
  asset_class: AssetClass;
  units: number;
  avg_buy_price: number;
  current_price: number;
  invested_amount: number;
  current_value: number;
  is_80c_eligible: boolean;
  account_name?: string | null;
  gain_amount: number;
  gain_pct: number;
}

export interface SipPlan {
  id: number;
  account_id: number;
  holding_id?: number | null;
  fund_name: string;
  monthly_amount: number;
  sip_day: number;
  annual_step_up_pct: number;
  is_80c_eligible: boolean;
  status: "active" | "paused";
  account_name?: string | null;
}

export interface AssetAllocationItem {
  asset_class: string;
  invested_amount: number;
  current_value: number;
  share_pct: number;
}

export interface WealthSummary {
  total_invested: number;
  total_current_value: number;
  unrealized_gain: number;
  unrealized_gain_pct: number;
  portfolio_xirr_pct: number | null;
  monthly_sip_commitment: number;
  holdings: InvestmentHolding[];
  sips: SipPlan[];
  asset_allocation: AssetAllocationItem[];
}

export interface TaxRegimeBreakdown {
  regime: "new" | "old";
  gross_income: number;
  standard_deduction: number;
  total_deductions: number;
  taxable_income: number;
  base_tax: number;
  rebate_87a: number;
  cess_4pct: number;
  total_tax: number;
  effective_rate_pct: number;
}

export interface TaxSummary {
  financial_year: string;
  annual_gross_income: number;
  regime_preference: "auto" | "new" | "old";
  auto_80c_elss_ppf: number;
  manual_80c: number;
  total_80c_claimed: number;
  remaining_80c_headroom: number;
  section_80ccd1b_nps: number;
  section_80d_health: number;
  hra_exemption: number;
  home_loan_interest_24b: number;
  new_regime: TaxRegimeBreakdown;
  old_regime: TaxRegimeBreakdown;
  recommended_regime: "new" | "old";
  estimated_tax_savings: number;
  recommendations: string[];
}
