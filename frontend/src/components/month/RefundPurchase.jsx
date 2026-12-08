import { useState } from 'react'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'

export default function RefundPurchase({ tx, disabled, onLinked, t }) {
  const fmt = useFmt()
  const [choices, setChoices] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  async function run(action) {
    setBusy(true)
    try { setError(false); await action() }
    catch { setError(true) }
    finally { setBusy(false) }
  }
  async function link(id) {
    await api.linkRefund(tx.id, id)
    await onLinked()
  }
  return <fieldset disabled={disabled || busy} className="space-y-1">
    <button className="min-h-11 text-sm font-semibold text-violet-800" type="button" onClick={() =>
      run(() => tx.refund_for ? link(null) : api.refundCandidates(tx.id).then(setChoices))}>
      {t(tx.refund_for ? 'repay.unlinkRefund' : tx.is_refund ? 'repay.linkRefund' : 'dashboard.link')}
    </button>
    {choices?.map(p => <button key={p.id} className="block min-h-11 text-sm text-left break-words" type="button"
      onClick={() => run(() => link(p.id))}>{p.date} · {p.label} · {fmt((p.remaining ?? p.gross) / 100)}</button>)}
    {choices?.length === 0 && <p>{t('repay.noPurchases')}</p>}
    {error && <p role="alert">{t('month_detail.update_failed')}</p>}
  </fieldset>
}
