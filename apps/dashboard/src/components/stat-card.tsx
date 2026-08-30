interface StatCardProps {
  label: string
  value: string | number
  sub?: string
  highlight?: 'good' | 'bad' | 'neutral'
}

export default function StatCard({ label, value, sub, highlight }: StatCardProps) {
  const valueColor =
    highlight === 'good'    ? 'text-emerald-700' :
    highlight === 'bad'     ? 'text-red-700'      :
    'text-slate-900'

  return (
    <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${valueColor}`}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-slate-400">{sub}</p>}
    </div>
  )
}
