// Pictogrammes du catalogue français et couleurs des tuiles dans les vues bancaires.
const symbols = {
  Alimentation: ['#c2410c', 'M2 4h3l3 12h11l3-9H6 M9 20h1m7 0h1'],
  Transport: ['#0f766e', 'M6 4q6-3 12 0v12H6z M6 10h12 M8 14h1m6 0h1 M9 16l-3 5m9-5 3 5 M8 19h8'],
  Shopping: ['#be185d', 'M5 8h14l1 13H4z M9 9V6a3 3 0 0 1 6 0v3'],
  Restaurants: ['#7e22ce', 'M4 3l5 5m-3-7 5 5m-9-1 5 5q2 2 4 0l1-1m-2 2 10 10 M4 21l6-6m4-6q1-4 7-7 0 6-5 10z'],
  'Revenus locatifs': ['#0f766e', 'M14 4a5 5 0 1 1-2 9l-7 7H2v-3l8-8a5 5 0 0 1 4-5z M16 7h1'],
  Logement: ['#2563eb', 'M2 11l10-8 10 8 M5 10v11h14V10 M10 21v-7h4v7'],
  'Virements internes': ['#4338ca', 'M3 7h17m-5-5 5 5-5 5 M21 17H4m5-5-5 5 5 5'],
  Général: ['#64748b', 'M4 13a6 6 0 1 1 9-7 M10 10h11v11H10z'],
  Loisirs: ['#b45309', 'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4z M14 7v2m0 2v2m0 2v2'],
  'Services et abonnements': ['#2563eb', 'M6 18a4 4 0 0 1-1-8 7 7 0 0 1 13-1 5 5 0 0 1 0 10H6z'],
  Santé: ['#15803d', 'M12 21 3 12C-2 4 7-1 12 6c5-7 14-2 9 6z'],
}

export default function CategoryIcon({ name, category, compact = false }) {
  const symbol = symbols[name]
  const color = symbol?.[0] ?? category?.color ?? '#64748b'
  return (
    <span aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-lg ${compact ? 'h-5 w-5' : 'h-8 w-8'}`}
      style={{ color, backgroundColor: `color-mix(in srgb, ${color} 12%, transparent)` }}>
      {symbol ? (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"
          strokeLinejoin="round" className={compact ? 'h-3.5 w-3.5' : 'h-5 w-5'}>
          <path d={symbol[1]} />
        </svg>
      ) : <span className="text-sm">{category?.icon ?? '•'}</span>}
    </span>
  )
}
