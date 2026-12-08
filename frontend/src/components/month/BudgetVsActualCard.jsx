import { useTranslation } from 'react-i18next'
import { useFmt } from '../../hooks/useFmt'

function MemberAmounts({ members, amounts, bar = false }) {
  const { t } = useTranslation()
  const fmt = useFmt()
  const [first, second] = members
  const parts = [
    first && { ...first, labelStyle: 'text-left text-red-700', barStyle: 'bg-red-600' },
    { id: 'joint', name: t('net.joint'), labelStyle: 'col-start-2 text-center text-slate-700', barStyle: 'bg-slate-500' },
    second && { ...second, labelStyle: 'col-start-3 text-right text-blue-700', barStyle: 'bg-blue-600' },
  ].filter(Boolean)
  return <>
    <span className="grid grid-cols-3 items-end gap-1 text-xs tabular-nums">
      {parts.map(({ id, name, labelStyle }) => (
        <span key={id} className={labelStyle}>
          <span className="block break-words">{name}</span>
          <strong className="block break-words text-sm">{fmt((amounts[id] || 0) / 100)}</strong>
        </span>
      ))}
    </span>
    {bar && <span aria-hidden="true" className="mt-1.5 flex h-2 overflow-hidden rounded-full bg-slate-100">
      {parts.map(({ id, barStyle }) => (
        <span key={id} className={barStyle}
          style={{ flexGrow: Math.max(0, amounts[id] || 0), flexBasis: 0 }} />
      ))}
    </span>}
    {Boolean(amounts.unassigned) && <span className="mt-1 block text-xs text-slate-600">
      {t('net.unassigned')} · {fmt(amounts.unassigned / 100)}
    </span>}
  </>
}

export default function BudgetVsActualCard({ spending, selected, onSelect, onSelectTodo }) {
  const { t } = useTranslation()
  if (!spending?.rows.length) return null
  return (
    <section className="overflow-hidden rounded-2xl border border-slate-100 bg-white">
      <header className="border-b border-slate-100 px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-800">{t('month_detail.by_category')}</h2>
        <p className="mt-1 text-xs text-slate-500">{t('month_detail.cat_tap_hint')}</p>
      </header>
      <div className="divide-y divide-slate-100">
        {spending.rows.map(({ category, icon, amounts }) => (
          <button key={JSON.stringify(category)} type="button" aria-pressed={category != null && selected === category}
            onClick={() => category == null ? onSelectTodo() : onSelect(category)}
            className="block w-full px-4 py-3 text-left active:bg-slate-50 aria-pressed:bg-violet-50">
            <span className="mb-2 flex items-center gap-2 text-sm font-semibold text-slate-800">
              <span aria-hidden="true">{icon}</span>
              <span className="min-w-0 break-words">{category ?? t('month_detail.uncategorized_row')}</span>
            </span>
            <MemberAmounts members={spending.members} amounts={amounts} bar />
          </button>
        ))}
      </div>
      <footer className="space-y-2 bg-slate-50 px-4 py-3">
        <h3 className="text-sm font-semibold">{t('month_detail.total')}</h3>
        <MemberAmounts members={spending.members} amounts={spending.totals} />
      </footer>
    </section>
  )
}
