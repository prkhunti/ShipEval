'use client'

import { useEffect, useState, useCallback } from 'react'
import Link from 'next/link'
import { api, Run, pct, fmt, shortId, relativeTime } from '@/lib/api'
import Badge from '@/components/badge'

const SUITES = ['', 'groundedness', 'injection', 'schema_output', 'regression', 'refusal', 'bias']
const STATUSES = ['', 'pending', 'running', 'completed', 'failed']
const PAGE_SIZE = 20

export default function RunsPage() {
  const [runs, setRuns] = useState<Run[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(0)
  const [suite, setSuite] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.runs.list({
        suite:  suite  || undefined,
        status: status || undefined,
        skip:   page * PAGE_SIZE,
        limit:  PAGE_SIZE,
      })
      setRuns(data.items)
      setTotal(data.total)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [suite, status, page])

  useEffect(() => { load() }, [load])

  // Reset to page 0 when filters change
  const handleFilter = (setter: (v: string) => void) => (e: React.ChangeEvent<HTMLSelectElement>) => {
    setter(e.target.value)
    setPage(0)
  }

  const pages = Math.ceil(total / PAGE_SIZE)

  return (
    <div>
      {/* Header */}
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Eval Runs</h1>
          <p className="mt-0.5 text-sm text-slate-500">{total} total</p>
        </div>
      </div>

      {/* Filters */}
      <div className="mb-4 flex flex-wrap gap-3">
        <select
          value={suite}
          onChange={handleFilter(setSuite)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          <option value="">All suites</option>
          {SUITES.filter(Boolean).map(s => <option key={s} value={s}>{s}</option>)}
        </select>

        <select
          value={status}
          onChange={handleFilter(setStatus)}
          className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          <option value="">All statuses</option>
          {STATUSES.filter(Boolean).map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      {/* Table */}
      {error && (
        <div className="mb-4 rounded-md bg-red-50 p-4 text-sm text-red-700">
          Failed to load: {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left">
              <th className="px-4 py-3 font-medium text-slate-600">Run</th>
              <th className="px-4 py-3 font-medium text-slate-600">Suite</th>
              <th className="px-4 py-3 font-medium text-slate-600">Status</th>
              <th className="px-4 py-3 font-medium text-slate-600">Gate</th>
              <th className="px-4 py-3 font-medium text-slate-600">Pass rate</th>
              <th className="px-4 py-3 font-medium text-slate-600">Mean score</th>
              <th className="px-4 py-3 font-medium text-slate-600">Cases</th>
              <th className="px-4 py-3 font-medium text-slate-600">Triggered by</th>
              <th className="px-4 py-3 font-medium text-slate-600">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-400">
                  Loading…
                </td>
              </tr>
            ) : runs.length === 0 ? (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-400">
                  No runs found.
                </td>
              </tr>
            ) : (
              runs.map(run => (
                <tr key={run.id} className="hover:bg-slate-50 transition-colors">
                  <td className="px-4 py-3 font-mono text-xs text-indigo-600">
                    <Link href={`/runs/${run.id}`} className="hover:underline">
                      {shortId(run.id)}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-slate-700">{run.suite}</td>
                  <td className="px-4 py-3"><Badge value={run.status} type="status" /></td>
                  <td className="px-4 py-3"><Badge value={run.gate_passed} type="gate" /></td>
                  <td className="px-4 py-3 tabular-nums">{pct(run.pass_rate)}</td>
                  <td className="px-4 py-3 tabular-nums">{fmt(run.mean_score, 3)}</td>
                  <td className="px-4 py-3 tabular-nums text-slate-500">
                    {run.total_cases ?? '—'}
                  </td>
                  <td className="px-4 py-3 text-slate-500">{run.triggered_by ?? '—'}</td>
                  <td className="px-4 py-3 text-slate-400">{relativeTime(run.created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {pages > 1 && (
        <div className="mt-4 flex items-center justify-between">
          <p className="text-sm text-slate-500">
            Page {page + 1} of {pages}
          </p>
          <div className="flex gap-2">
            <button
              onClick={() => setPage(p => Math.max(0, p - 1))}
              disabled={page === 0}
              className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm disabled:opacity-40 hover:bg-slate-50"
            >
              Previous
            </button>
            <button
              onClick={() => setPage(p => Math.min(pages - 1, p + 1))}
              disabled={page >= pages - 1}
              className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm disabled:opacity-40 hover:bg-slate-50"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
