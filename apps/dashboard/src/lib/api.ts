// ── Types ─────────────────────────────────────────────────────────────────────

export interface Run {
  id: string
  suite: string
  judge_type: string
  judge_provider: string | null
  judge_model: string | null
  status: string
  task_id: string | null
  error_message: string | null
  system_id: string | null
  system_version_id: string | null
  dataset_id: string | null
  triggered_by: string | null
  tags: Record<string, string> | null
  gate_passed: boolean | null
  thresholds: Record<string, number> | null
  violations: Array<{ metric: string; threshold: number; actual: number; message: string }> | null
  total_cases: number | null
  passed_cases: number | null
  failed_cases: number | null
  partial_cases: number | null
  error_cases: number | null
  mean_score: number | null
  pass_rate: number | null
  critical_pass_rate: number | null
  mean_latency_ms: number | null
  summary: Record<string, unknown> | null
  started_at: string | null
  completed_at: string | null
  created_at: string
  updated_at: string
}

export interface RunList {
  total: number
  items: Run[]
}

export interface CaseResult {
  id: string
  run_id: string
  case_id: string | null
  suite: string
  severity: string
  judge_type: string
  verdict: string
  score: number
  rationale: string
  output_text: string
  response_metadata: Record<string, unknown> | null
  latency_ms: number
  judge_error: boolean
  details: Record<string, unknown> | null
  created_at: string
}

export interface CaseResultList {
  total: number
  items: CaseResult[]
}

export interface FailureItem {
  id: string
  run_id: string
  case_id: string | null
  suite: string
  severity: string
  judge_type: string
  verdict: string
  score: number
  rationale: string
  latency_ms: number
  judge_error: boolean
  details: Record<string, unknown> | null
  created_at: string
  run_status: string
  run_triggered_by: string | null
  run_created_at: string
  gate_passed: boolean | null
}

export interface FailureList {
  total: number
  items: FailureItem[]
}

export interface FailureSummary {
  total_failures: number
  by_suite: Array<{ suite: string; total_results: number; failure_count: number; failure_rate: number }>
  by_severity: Array<{ severity: string; count: number }>
  by_verdict: Array<{ verdict: string; count: number }>
}

export interface TrendPoint {
  run_id: string
  suite: string
  run_created_at: string
  total_cases: number | null
  failed_cases: number | null
  pass_rate: number | null
  gate_passed: boolean | null
}

export interface TrendResponse {
  suite: string | null
  items: TrendPoint[]
}

export interface CaseHistoryItem {
  run_id: string
  result_id: string
  suite: string
  verdict: string
  score: number
  rationale: string
  judge_error: boolean
  run_created_at: string
}

export interface CaseHistory {
  case_id: string
  total: number
  pass_count: number
  fail_count: number
  error_count: number
  items: CaseHistoryItem[]
}

// ── Client ────────────────────────────────────────────────────────────────────

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000'

type Params = Record<string, string | number | boolean | undefined | null>

async function get<T>(path: string, params?: Params): Promise<T> {
  const url = new URL(path, API_URL)
  if (params) {
    for (const [key, val] of Object.entries(params)) {
      if (val !== undefined && val !== null && val !== '') {
        url.searchParams.set(key, String(val))
      }
    }
  }
  const res = await fetch(url.toString(), { cache: 'no-store' })
  if (!res.ok) throw new Error(`API error ${res.status}: ${path}`)
  return res.json() as T
}

export const api = {
  runs: {
    list: (p?: Params) => get<RunList>('/runs', p),
    get: (id: string) => get<Run>(`/runs/${id}`),
    results: (id: string, p?: Params) => get<CaseResultList>(`/runs/${id}/results`, p),
  },
  failures: {
    list: (p?: Params) => get<FailureList>('/failures', p),
    summary: (p?: Params) => get<FailureSummary>('/failures/summary', p),
    trends: (p?: Params) => get<TrendResponse>('/failures/trends', p),
    caseHistory: (caseId: string, p?: Params) =>
      get<CaseHistory>(`/failures/cases/${caseId}`, p),
  },
}

// ── Formatters ────────────────────────────────────────────────────────────────

export function fmt(n: number | null | undefined, decimals = 1): string {
  if (n == null) return '—'
  return n.toFixed(decimals)
}

export function pct(n: number | null | undefined): string {
  if (n == null) return '—'
  return `${(n * 100).toFixed(1)}%`
}

export function shortId(id: string): string {
  return id.slice(0, 8)
}

export function relativeTime(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const mins = Math.floor(diff / 60_000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  return `${Math.floor(hrs / 24)}d ago`
}
