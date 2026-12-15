import Link from 'next/link'

const links = [
  { href: '/runs',            label: 'Runs' },
  { href: '/failures',        label: 'Failures' },
  { href: '/failures/trends', label: 'Trends' },
]

export default function Nav() {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-2 sm:gap-8 px-4 sm:px-6 py-3">
        <Link href="/runs" className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="rounded bg-indigo-600 px-1.5 py-0.5 text-xs font-bold text-white tracking-wide">
            SE
          </span>
          ShipEval
        </Link>
        <nav className="flex gap-1">
          {links.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              className="rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900 transition-colors"
            >
              {label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  )
}
