'use client'

import { useEffect, useState } from 'react'
import { useParams } from 'next/navigation'
import Link from 'next/link'
import { api, CaseHistory, pct, fmt, shortId, relativeTime } from '@/lib/api'
import Badge from '@/components/badge'
import StatCard from '@/components/stat-card'

export default function CaseHistoryPage() {
  const params = useParams()
  const case_id = typeof params?.case_id === 'string' ? params.case_id : ''

  const [history, setHistory] = useState<CaseHistory | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api.failures.caseHistory(case_id)
      .then(setHistory)
      .catch(e => setError(String(e)))
      .finally(() => setLoading(false))
  }, [case_id])

  if (loading) return (
    <div className="flex h-64 items-center justify-center text-sm text-slate-400">Loading…</div>
  )

  if (error) return (
    <div className="rounded-md bg-red-50 p-4 text-sm text-red-700">
      {error.includes('404') ? 'Case not found.' : error}
    </div>
  )

  if (!history) return null

  const passRate = history.total > 0 ? history.pass_count / history.total : null

  return (
    <div>
      {/* Breadcrumb */}
      <div className="mb-4 flex items-center gap-2 text-sm text-slate-500">
        <Link href="/failures" className="hover:text-indigo-600">Failures</Link>
        <span>/</span>
        <span>Case history</span>
        <span>/</span>
        <span className="font-mono text-xs text-slate-700">{shortId(case_id)}</span>
      </div>

      <h1 className="mb-1 text-xl font-semibold text-slate-900">Case history</h1>
      <p className="mb-6 font-mono text-sm text-slate-400">{case_id}</p>

      {/* Stats */}
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-5">
        <StatCard label="Total runs" value={history.total} />
        <StatCard label="Passed"     value={history.pass_count}  highlight={history.pass_count > 0 ? 'good' : undefined} />
        <StatCard label="Failed"     value={history.fail_count}  highlight={history.fail_count > 0 ? 'bad' : undefined} />
        <StatCard label="Errors"     value={history.error_count} highlight={history.error_count > 0 ? 'bad' : undefined} />
        <StatCard label="Pass rate"  value={pct(passRate)}
          highlight={passRate != null ? (passRate >= 0.8 ? 'good' : 'bad') : undefined} />
      </div>

      {/* History table */}
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left">
              <th className="px-4 py-3 font-medium text-slate-600">Run</th>
              <th className="px-4 py-3 font-medium text-slate-600">Suite</th>
              <th className="px-4 py-3 font-medium text-slate-600">Verdict</th>
              <th className="px-4 py-3 font-medium text-slate-600">Score</th>
              <th className="px-4 py-3 font-medium text-slate-600 max-w-sm">Rationale</th>
              <th className="px-4 py-3 font-medium text-slate-600">When</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {history.items.map(item => (
              <tr key={item.result_id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono text-xs text-indigo-600">
                  <Link href={`/runs/${item.run_id}`} className="hover:underline">
                    {shortId(item.run_id)}
                  </Link>
                </td>
                <td className="px-4 py-3 text-slate-700">{item.suite}</td>
                <td className="px-4 py-3"><Badge value={item.verdict} type="verdict" /></td>
                <td className="px-4 py-3 tabular-nums font-medium">
                  <span className={
                    item.score >= 0.8 ? 'text-emerald-700' :
                    item.score >= 0.4 ? 'text-amber-700'   : 'text-red-700'
                  }>
                    {fmt(item.score, 3)}
                  </span>
                </td>
                <td className="px-4 py-3 max-w-sm">
                  <p className="truncate text-slate-600" title={item.rationale}>
                    {item.rationale || '—'}
                  </p>
                </td>
                <td className="px-4 py-3 text-slate-400">{relativeTime(item.run_created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
