'use client'

import { useEffect, useState, useCallback } from 'react'
import { api, TrendPoint, pct, shortId, relativeTime } from '@/lib/api'
import Badge from '@/components/badge'

const SUITES = ['', 'groundedness', 'injection', 'schema_output', 'regression', 'refusal', 'bias']
const LIMITS = [10, 20, 50]

// ── SVG sparkline ─────────────────────────────────────────────────────────────

function TrendChart({ items }: { items: TrendPoint[] }) {
  if (items.length === 0) return null

  const W = 800
  const H = 180
  const PAD = { top: 16, right: 16, bottom: 32, left: 40 }
  const inner = { w: W - PAD.left - PAD.right, h: H - PAD.top - PAD.bottom }

  const rates = items.map(p => p.pass_rate ?? 0)
  const xStep = inner.w / Math.max(items.length - 1, 1)

  const toX = (i: number) => PAD.left + i * xStep
  const toY = (v: number) => PAD.top + inner.h - v * inner.h

  // Build path
  const pts = items.map((p, i) => ({ x: toX(i), y: toY(p.pass_rate ?? 0) }))
  const d = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')

  // Fill area
  const areaD = `${d} L${pts[pts.length - 1].x.toFixed(1)},${(PAD.top + inner.h).toFixed(1)} L${PAD.left.toFixed(1)},${(PAD.top + inner.h).toFixed(1)} Z`

  // Y gridlines at 0, 0.5, 1.0
  const yTicks = [0, 0.5, 1.0]

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" aria-label="Pass rate trend">
      {/* Grid */}
      {yTicks.map(t => (
        <g key={t}>
          <line
            x1={PAD.left} y1={toY(t)} x2={PAD.left + inner.w} y2={toY(t)}
            stroke="#e2e8f0" strokeWidth={1}
          />
          <text x={PAD.left - 6} y={toY(t) + 4} textAnchor="end"
            fontSize={10} fill="#94a3b8">
            {(t * 100).toFixed(0)}%
          </text>
        </g>
      ))}

      {/* 80% threshold line */}
      <line
        x1={PAD.left} y1={toY(0.8)} x2={PAD.left + inner.w} y2={toY(0.8)}
        stroke="#f87171" strokeWidth={1} strokeDasharray="4 3" opacity={0.6}
      />
      <text x={PAD.left + inner.w + 4} y={toY(0.8) + 4} fontSize={9} fill="#f87171">80%</text>

      {/* Area fill */}
      <path d={areaD} fill="#6366f1" opacity={0.08} />

      {/* Line */}
      <path d={d} fill="none" stroke="#6366f1" strokeWidth={2} strokeLinejoin="round" />

      {/* Dots */}
      {pts.map((p, i) => {
        const rate = items[i].pass_rate ?? 0
        const color = rate >= 0.9 ? '#10b981' : rate >= 0.7 ? '#f59e0b' : '#ef4444'
        return (
          <circle key={i} cx={p.x} cy={p.y} r={4} fill={color} stroke="white" strokeWidth={1.5}>
            <title>{`Run ${shortId(items[i].run_id)}: ${pct(rate)}`}</title>
          </circle>
        )
      })}

      {/* X-axis labels — show every nth label to avoid overlap */}
      {items.map((p, i) => {
        const step = Math.ceil(items.length / 8)
        if (i % step !== 0 && i !== items.length - 1) return null
        return (
          <text key={i} x={toX(i)} y={H - 4} textAnchor="middle" fontSize={9} fill="#94a3b8">
            {shortId(p.run_id)}
          </text>
        )
      })}
    </svg>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function TrendsPage() {
  const [suite, setSuite]   = useState('')
  const [limit, setLimit]   = useState(20)
  const [items, setItems]   = useState<TrendPoint[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError]   = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.failures.trends({ suite: suite || undefined, limit })
      setItems(data.items)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
    }
  }, [suite, limit])

  useEffect(() => { load() }, [load])

  // Summary stats
  const latest = items.at(-1)
  const avgRate = items.length
    ? items.reduce((s, p) => s + (p.pass_rate ?? 0), 0) / items.length
    : null
  const blocked = items.filter(p => p.gate_passed === false).length

  return (
    <div>
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-xl font-semibold text-slate-900">Pass-rate Trends</h1>
        <div className="flex gap-3">
          <select value={suite} onChange={e => setSuite(e.target.value)}
            className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
            <option value="">All suites</option>
            {SUITES.filter(Boolean).map(s => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={limit} onChange={e => setLimit(Number(e.target.value))}
            className="rounded-md border border-slate-200 bg-white px-3 py-1.5 text-sm">
            {LIMITS.map(l => <option key={l} value={l}>Last {l} runs</option>)}
          </select>
        </div>
      </div>

      {/* Quick stats */}
      {items.length > 0 && (
        <div className="mb-6 grid grid-cols-3 gap-4">
          <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Latest pass rate</p>
            <p className={`mt-1 text-2xl font-semibold ${(latest?.pass_rate ?? 0) >= 0.8 ? 'text-emerald-700' : 'text-red-700'}`}>
              {pct(latest?.pass_rate)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Avg pass rate</p>
            <p className={`mt-1 text-2xl font-semibold ${(avgRate ?? 0) >= 0.8 ? 'text-emerald-700' : 'text-amber-700'}`}>
              {pct(avgRate)}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Blocked runs</p>
            <p className={`mt-1 text-2xl font-semibold ${blocked > 0 ? 'text-red-700' : 'text-slate-900'}`}>
              {blocked} / {items.length}
            </p>
          </div>
        </div>
      )}

      {error && <div className="mb-4 rounded-md bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {/* Chart */}
      <div className="mb-6 rounded-lg border border-slate-200 bg-white p-6">
        {loading ? (
          <div className="flex h-44 items-center justify-center text-sm text-slate-400">Loading…</div>
        ) : items.length === 0 ? (
          <div className="flex h-44 items-center justify-center text-sm text-slate-400">
            No completed runs yet.
          </div>
        ) : (
          <TrendChart items={items} />
        )}
      </div>

      {/* Table */}
      {items.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-left">
                <th className="px-4 py-3 font-medium text-slate-600">Run</th>
                <th className="px-4 py-3 font-medium text-slate-600">Suite</th>
                <th className="px-4 py-3 font-medium text-slate-600">Pass rate</th>
                <th className="px-4 py-3 font-medium text-slate-600">Total</th>
                <th className="px-4 py-3 font-medium text-slate-600">Failed</th>
                <th className="px-4 py-3 font-medium text-slate-600">Gate</th>
                <th className="px-4 py-3 font-medium text-slate-600">When</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...items].reverse().map(p => (
                <tr key={p.run_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs text-indigo-600">
                    <a href={`/runs/${p.run_id}`} className="hover:underline">{shortId(p.run_id)}</a>
                  </td>
                  <td className="px-4 py-3 text-slate-700">{p.suite}</td>
                  <td className="px-4 py-3 tabular-nums font-medium">
                    <span className={(p.pass_rate ?? 0) >= 0.8 ? 'text-emerald-700' : 'text-red-700'}>
                      {pct(p.pass_rate)}
                    </span>
                  </td>
                  <td className="px-4 py-3 tabular-nums text-slate-500">{p.total_cases ?? '—'}</td>
                  <td className="px-4 py-3 tabular-nums text-slate-500">{p.failed_cases ?? '—'}</td>
                  <td className="px-4 py-3"><Badge value={p.gate_passed} type="gate" /></td>
                  <td className="px-4 py-3 text-slate-400">{relativeTime(p.run_created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
