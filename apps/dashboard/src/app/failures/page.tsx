'use client'

import { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'
import { api, FailureItem, FailureSummary, pct, fmt, shortId, relativeTime } from '@/lib/api'
import Badge from '@/components/badge'

const PAGE_SIZE = 50
const SUITES = ['', 'groundedness', 'injection', 'schema_output', 'regression', 'refusal', 'bias']
const SEVERITIES = ['', 'critical', 'high', 'medium', 'low']
const VERDICTS = ['', 'fail', 'partial', 'error']

export default function FailuresPage() {
  const [summary, setSummary] = useState<FailureSummary | null>(null)
  const [failures, setFailures] = useState<FailureItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(0)

  const [suite, setSuite]       = useState('')
  const [severity, setSeverity] = useState('')
  const [verdict, setVerdict]   = useState('')
  const [judgeError, setJudgeError] = useState('')
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')

  // Load summary once (no filters on summary)
  useEffect(() => {
    api.failures.summary().then(setSummary).catch(() => {})
  }, [])

  const loadList = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.failures.list({
        suite:       suite       || undefined,
        severity:    severity    || undefined,
        verdict:     verdict     || undefined,
        judge_error: judgeError === '' ? undefined : judgeError === 'true',
        skip:        page * PAGE_SIZE,
        limit:       PAGE_SIZE,
      })
      setFailures(data.items)
      setTotal(data.total)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [suite, severity, verdict, judgeError, page])

  useEffect(() => { loadList() }, [loadList])

  const handleFilter =
    (setter: (v: string) => void) =>
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      setter(e.target.value)
      setPage(0)
    }

  const pages = Math.ceil(total / PAGE_SIZE)

  return (
    <div>
      <h1 className="mb-6 text-xl font-semibold text-slate-900">Failure Explorer</h1>

      {/* Summary section */}
      {summary && (
        <div className="mb-8 grid gap-4 lg:grid-cols-3">
          {/* Total */}
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Total failures</p>
            <p className="mt-1 text-3xl font-bold text-red-700">{summary.total_failures}</p>
          </div>

          {/* By suite */}
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <p className="mb-3 text-xs font-medium uppercase tracking-wide text-slate-500">By suite</p>
            <div className="space-y-2">
              {summary.by_suite.map(s => (
                <div key={s.suite} className="flex items-center gap-2">
                  <span className="w-28 truncate text-sm text-slate-700">{s.suite}</span>
                  <div className="flex-1 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-2 rounded-full bg-red-400"
                      style={{ width: `${Math.min(100, s.failure_rate * 100)}%` }}
                    />
                  </div>
                  <span className="w-12 text-right text-xs tabular-nums text-slate-500">
                    {pct(s.failure_rate)}
                  </span>
                  <span className="w-8 text-right text-xs tabular-nums text-slate-400">
                    ({s.failure_count})
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* By severity + verdict */}
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="mb-4">
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">By severity</p>
              <div className="flex flex-wrap gap-2">
                {summary.by_severity.map(s => (
                  <div key={s.severity} className="flex items-center gap-1.5">
                    <Badge value={s.severity} type="severity" />
                    <span className="text-sm font-medium text-slate-700">{s.count}</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">By verdict</p>
              <div className="flex flex-wrap gap-2">
                {summary.by_verdict.map(v => (
                  <div key={v.verdict} className="flex items-center gap-1.5">
                    <Badge value={v.verdict} type="verdict" />
                    <span className="text-sm font-medium text-slate-700">{v.count}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="mb-4 flex flex-wrap gap-3">
        <select value={suite} onChange={handleFilter(setSuite)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
          <option value="">All suites</option>
          {SUITES.filter(Boolean).map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={severity} onChange={handleFilter(setSeverity)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
          <option value="">All severities</option>
          {SEVERITIES.filter(Boolean).map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={verdict} onChange={handleFilter(setVerdict)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
          <option value="">All verdicts</option>
          {VERDICTS.filter(Boolean).map(v => <option key={v} value={v}>{v}</option>)}
        </select>
        <select value={judgeError} onChange={handleFilter(setJudgeError)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
          <option value="">Judge errors: all</option>
          <option value="true">Judge errors only</option>
          <option value="false">Exclude judge errors</option>
        </select>
      </div>

      {error && (
        <div className="mb-4 rounded-md bg-red-50 p-4 text-sm text-red-700">{error}</div>
      )}

      {/* Table */}
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left">
              <th className="px-4 py-3 font-medium text-slate-600">Case</th>
              <th className="px-4 py-3 font-medium text-slate-600">Suite</th>
              <th className="px-4 py-3 font-medium text-slate-600">Severity</th>
              <th className="px-4 py-3 font-medium text-slate-600">Verdict</th>
              <th className="px-4 py-3 font-medium text-slate-600">Score</th>
              <th className="px-4 py-3 font-medium text-slate-600">Run</th>
              <th className="px-4 py-3 font-medium text-slate-600">Gate</th>
              <th className="px-4 py-3 font-medium text-slate-600 max-w-xs">Rationale</th>
              <th className="px-4 py-3 font-medium text-slate-600">When</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-400">Loading…</td>
              </tr>
            ) : failures.length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-400">No failures found.</td>
              </tr>
            ) : (
              failures.map(f => (
                <tr key={f.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    {f.case_id ? (
                      <Link href={`/failures/cases/${f.case_id}`}
                        className="font-mono text-xs text-indigo-600 hover:underline">
                        {shortId(f.case_id)}
                      </Link>
                    ) : <span className="font-mono text-xs text-slate-400">—</span>}
                  </td>
                  <td className="px-4 py-3 text-slate-700">{f.suite}</td>
                  <td className="px-4 py-3"><Badge value={f.severity} type="severity" /></td>
                  <td className="px-4 py-3"><Badge value={f.verdict} type="verdict" /></td>
                  <td className="px-4 py-3 tabular-nums font-medium">
                    <span className={f.score >= 0.4 ? 'text-amber-700' : 'text-red-700'}>
                      {fmt(f.score, 3)}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-indigo-600">
                    <Link href={`/runs/${f.run_id}`} className="hover:underline">
                      {shortId(f.run_id)}
                    </Link>
                  </td>
                  <td className="px-4 py-3"><Badge value={f.gate_passed} type="gate" /></td>
                  <td className="px-4 py-3 max-w-xs">
                    <p className="truncate text-slate-600" title={f.rationale}>{f.rationale || '—'}</p>
                  </td>
                  <td className="px-4 py-3 text-slate-400">{relativeTime(f.run_created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {pages > 1 && (
        <div className="mt-4 flex items-center justify-between">
          <p className="text-sm text-slate-500">Page {page + 1} of {pages} · {total} total</p>
          <div className="flex gap-2">
            <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
              className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm disabled:opacity-40 hover:bg-slate-50">
              Previous
            </button>
            <button onClick={() => setPage(p => Math.min(pages - 1, p + 1))} disabled={page >= pages - 1}
              className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm disabled:opacity-40 hover:bg-slate-50">
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
