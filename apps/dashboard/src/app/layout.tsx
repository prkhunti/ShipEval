import type { Metadata } from 'next'
import Nav from '@/components/nav'
import './globals.css'

export const metadata: Metadata = {
  title: 'SentinelEval',
  description: 'LLM evaluation and red-teaming dashboard',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Nav />
        <main className="mx-auto max-w-7xl px-6 py-8">{children}</main>
      </body>
    </html>
  )
}
