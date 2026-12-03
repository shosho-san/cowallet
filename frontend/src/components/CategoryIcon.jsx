// Pictogrammes du catalogue français et couleurs des tuiles dans les vues bancaires.
const symbols = {
  Alimentation: ['#c2410c', 'M2 4h3l3 12h11l3-9H6 M9 20h1m7 0h1'],
  Transport: ['#0f766e', 'M6 4q6-3 12 0v12H6z M6 10h12 M8 14h1m6 0h1 M9 16l-3 5m9-5 3 5 M8 19h8'],
  Shopping: ['#be185d', 'M5 8h14l1 13H4z M9 9V6a3 3 0 0 1 6 0v3'],
  Restaurant: ['#7e22ce', 'M4 3l5 5m-3-7 5 5m-9-1 5 5q2 2 4 0l1-1m-2 2 10 10 M4 21l6-6m4-6q1-4 7-7 0 6-5 10z'],
  'Crédit immobilier': ['#1d4ed8', 'M2 11l10-8 10 8 M5 10v11h14V10 M10 21v-7h4v7'],
  Assurance: ['#047857', 'M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M8 12l3 3 5-6'],
  "Retrait d'espèces": ['#15803d', 'M3 5h18v14H3z M6 9h1m10 6h1 M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0z'],
  'Téléphone et internet': ['#0369a1', 'M7 2h10q1 0 1 2v16q0 2-1 2H7q-1 0-1-2V4q0-2 1-2z M10 5h4m-3 14h2'],
  'Frais bancaires': ['#475569', 'M2 8l10-6 10 6z M5 11v7m5-7v7m5-7v7m4-7v7 M3 21h18'],
  'Virements internes': ['#4338ca', 'M3 7h17m-5-5 5 5-5 5 M21 17H4m5-5-5 5 5 5'],
  Location: ['#a16207', 'M14 4a5 5 0 1 1-2 9l-7 7H2v-3l8-8a5 5 0 0 1 4-5z M16 7h1'],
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
