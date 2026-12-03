import { useState } from 'react'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'

export default function ManualAssociation({ tx, disabled, onLink, t }) {
  const fmt = useFmt()
  const [choices, setChoices] = useState(null)
  const [selected, setSelected] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)

  async function toggle() {
    setSelected(null)
    if (choices !== null) { setChoices(null); return }
    setBusy(true)
    setError(false)
    try { setChoices(await api.manualCandidates(tx.id)) }
    catch { setError(true) }
    finally { setBusy(false) }
  }

  return <fieldset disabled={disabled || busy} className="space-y-2">
    <button type="button" onClick={toggle} aria-expanded={choices !== null}
      className="min-h-11 rounded-xl border border-violet-300 px-3 text-sm font-semibold text-violet-800">
      {t('month_detail.manual_lookup')}
    </button>
    {error && <p role="alert">{t('month_detail.tx_load_error')}</p>}
    {choices !== null && <div className="space-y-2">
      <p className="text-sm text-slate-600">{t(choices.length ? 'month_detail.manual_window' : 'month_detail.manual_empty')}</p>
      {choices.map(c => <button key={c.id} type="button" aria-pressed={selected?.id === c.id}
        className="block w-full rounded-xl border p-3 text-left aria-pressed:border-violet-600"
        onClick={() => setSelected(c)}>
        <span className="block font-semibold">{c.description || t('month_detail.missing_merchant')}</span>
        <span className="block text-sm">{[c.date, c.source_provider, c.account_name, c.category].filter(Boolean).join(' · ')}</span>
        <span className="block text-sm">{t(c.amount < 0 ? 'month_detail.manual_credit' : 'month_detail.manual_debit')} · {fmt(Math.abs(c.amount))}</span>
      </button>)}
      {selected && <div className="space-y-2">
        <p className="text-sm">{t(selected.amount === tx.amount ? 'month_detail.manual_keep' : 'month_detail.manual_offset')}</p>
        <button type="button" className="min-h-11 rounded-xl bg-violet-700 px-4 font-semibold text-white"
          onClick={async () => {
            setBusy(true)
            try { await onLink(selected.id, selected.amount === tx.amount ? 'duplicate' : 'transfer') }
            finally { setBusy(false) }
          }}>{t('month_detail.manual_confirm')}</button>
      </div>}
    </div>}
  </fieldset>
}
