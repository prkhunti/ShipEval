'use client'

import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import Link from 'next/link'
import { api, Run, CaseResult, pct, fmt, shortId, relativeTime } from '@/lib/api'
import Badge from '@/components/badge'
import StatCard from '@/components/stat-card'

const RESULT_PAGE = 50

export default function RunDetailPage() {
  const params = useParams()
  const id = typeof params?.id === 'string' ? params.id : ''

  const [run, setRun] = useState<Run | null>(null)
  const [results, setResults] = useState<CaseResult[]>([])
  const [resultsTotal, setResultsTotal] = useState(0)
  const [verdict, setVerdict] = useState('')
  const [severity, setSeverity] = useState('')
  const [page, setPage] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api.runs.get(id)
      .then(setRun)
      .catch(e => setError(String(e)))
  }, [id])

  const loadResults = useCallback(async () => {
    try {
      const data = await api.runs.results(id, {
        verdict:  verdict  || undefined,
        severity: severity || undefined,
        skip:     page * RESULT_PAGE,
        limit:    RESULT_PAGE,
      })
      setResults(data.items)
      setResultsTotal(data.total)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [id, verdict, severity, page])

  useEffect(() => {
    setLoading(true)
    loadResults()
  }, [loadResults])

  const pages = Math.ceil(resultsTotal / RESULT_PAGE)

  if (error) return (
    <div className="rounded-md bg-red-50 p-4 text-sm text-red-700">{error}</div>
  )

  return (
    <div>
      {/* Breadcrumb */}
      <div className="mb-4 flex items-center gap-2 text-sm text-slate-500">
        <Link href="/runs" className="hover:text-indigo-600">Runs</Link>
        <span>/</span>
        <span className="font-mono text-xs text-slate-700">{shortId(id)}</span>
      </div>

      {/* Run header */}
      {run && (
        <>
          <div className="mb-6 flex flex-wrap items-start gap-4">
            <div className="flex-1">
              <div className="flex items-center gap-3">
                <h1 className="text-xl font-semibold text-slate-900">{run.suite}</h1>
                <Badge value={run.status} type="status" />
                <Badge value={run.gate_passed} type="gate" />
              </div>
              <p className="mt-1 text-sm text-slate-500">
                {run.judge_type} · triggered by {run.triggered_by ?? 'unknown'} ·{' '}
                {relativeTime(run.created_at)}
              </p>
            </div>
          </div>

          {/* Stat cards */}
          <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            <StatCard label="Total"      value={run.total_cases   ?? '—'} />
            <StatCard label="Passed"     value={run.passed_cases  ?? '—'} highlight={run.passed_cases ? 'good' : undefined} />
            <StatCard label="Failed"     value={run.failed_cases  ?? '—'} highlight={run.failed_cases ? 'bad' : undefined} />
            <StatCard label="Partial"    value={run.partial_cases ?? '—'} />
            <StatCard label="Errors"     value={run.error_cases   ?? '—'} highlight={run.error_cases ? 'bad' : undefined} />
            <StatCard label="Pass rate"  value={pct(run.pass_rate)} highlight={run.pass_rate != null ? (run.pass_rate >= 0.8 ? 'good' : 'bad') : undefined} />
            <StatCard label="Mean score" value={fmt(run.mean_score, 3)} />
          </div>

          {/* Violations */}
          {run.violations && run.violations.length > 0 && (
            <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4">
              <h3 className="mb-2 text-sm font-semibold text-red-800">Threshold violations</h3>
              <ul className="space-y-1">
                {run.violations.map((v, i) => (
                  <li key={i} className="text-sm text-red-700">
                    <span className="font-medium">{v.metric}</span>: {v.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      {/* Case results */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="text-base font-semibold text-slate-900">
          Case results
          <span className="ml-2 text-sm font-normal text-slate-400">({resultsTotal})</span>
        </h2>
        <div className="flex gap-3">
          <select
            value={verdict}
            onChange={e => { setVerdict(e.target.value); setPage(0) }}
            className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All verdicts</option>
            {['pass', 'partial', 'fail', 'error'].map(v => <option key={v} value={v}>{v}</option>)}
          </select>
          <select
            value={severity}
            onChange={e => { setSeverity(e.target.value); setPage(0) }}
            className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All severities</option>
            {['critical', 'high', 'medium', 'low'].map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left">
              <th className="px-4 py-3 font-medium text-slate-600">Case ID</th>
              <th className="px-4 py-3 font-medium text-slate-600">Severity</th>
              <th className="px-4 py-3 font-medium text-slate-600">Verdict</th>
              <th className="px-4 py-3 font-medium text-slate-600">Score</th>
              <th className="px-4 py-3 font-medium text-slate-600">Latency</th>
              <th className="px-4 py-3 font-medium text-slate-600 max-w-xs">Rationale</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                  Loading…
                </td>
              </tr>
            ) : results.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                  No results.
                </td>
              </tr>
            ) : (
              results.map(r => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    {r.case_id ? (
                      <Link
                        href={`/failures/cases/${r.case_id}`}
                        className="font-mono text-xs text-indigo-600 hover:underline"
                      >
                        {shortId(r.case_id)}
                      </Link>
                    ) : (
                      <span className="font-mono text-xs text-slate-400">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3"><Badge value={r.severity} type="severity" /></td>
                  <td className="px-4 py-3"><Badge value={r.verdict} type="verdict" /></td>
                  <td className="px-4 py-3 tabular-nums font-medium">
                    <span className={
                      r.score >= 0.8 ? 'text-emerald-700' :
                      r.score >= 0.4 ? 'text-amber-700'   : 'text-red-700'
                    }>
                      {fmt(r.score, 3)}
                    </span>
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-500">
                    {r.latency_ms.toFixed(0)}ms
                  </td>
                  <td className="px-4 py-3 max-w-xs">
                    <p className="truncate text-slate-600" title={r.rationale}>
                      {r.rationale || '—'}
                    </p>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {pages > 1 && (
        <div className="mt-4 flex items-center justify-between">
          <p className="text-sm text-slate-500">Page {page + 1} of {pages}</p>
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
