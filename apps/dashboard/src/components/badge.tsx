interface BadgeProps {
  value: string | boolean | null | undefined
  type?: 'verdict' | 'status' | 'gate' | 'severity'
}

const VERDICT: Record<string, string> = {
  pass:    'bg-emerald-100 text-emerald-800',
  partial: 'bg-amber-100 text-amber-800',
  fail:    'bg-red-100 text-red-800',
  error:   'bg-rose-100 text-rose-900',
}

const STATUS: Record<string, string> = {
  pending:   'bg-slate-100 text-slate-600',
  running:   'bg-blue-100 text-blue-800',
  completed: 'bg-emerald-100 text-emerald-800',
  failed:    'bg-red-100 text-red-800',
}

const SEVERITY: Record<string, string> = {
  critical: 'bg-red-100 text-red-800 font-semibold',
  high:     'bg-orange-100 text-orange-800',
  medium:   'bg-amber-100 text-amber-700',
  low:      'bg-slate-100 text-slate-600',
}

export default function Badge({ value, type = 'verdict' }: BadgeProps) {
  let label: string
  let cls: string

  if (type === 'gate') {
    if (value === true)  return <span className="inline-flex items-center rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">Passed</span>
    if (value === false) return <span className="inline-flex items-center rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">Blocked</span>
    return <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">—</span>
  }

  const str = String(value ?? '—')
  label = str

  if (type === 'verdict')  cls = VERDICT[str]  ?? 'bg-slate-100 text-slate-600'
  else if (type === 'status')   cls = STATUS[str]   ?? 'bg-slate-100 text-slate-600'
  else                          cls = SEVERITY[str] ?? 'bg-slate-100 text-slate-600'

  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      {label}
    </span>
  )
}
