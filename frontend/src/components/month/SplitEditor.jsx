import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { transactionListLabel } from './transactions'

export default function SplitEditor({ report, initialId, money, direction, onClose, onSaved }) {
  const { t } = useTranslation()
  const items = report.editable || []
  const initial = items.find(row => row.id === initialId)
  const [id, setId] = useState(initial?.id || '')
  const [percent, setPercent] = useState(String(initial?.percent ?? ''))
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const row = items.find(item => item.id === id)
  const valid = row && /^\d{1,3}$/.test(percent) && Number(percent) <= 100
  const key = valid ? id + ':' + Number(percent) : ''
  const firstShare = valid ? Math.floor((row.gross * Number(percent) + 50) / 100) : 0
  useEffect(() => {
    if (!key) return
    let active = true
    const timer = setTimeout(() => {
      api.previewSplit(id, Number(percent)).then(data => {
        if (active) setPreview({ key, data })
      }).catch(() => { if (active) setPreview({ key, error: true }) })
    }, 120)
    return () => { active = false; clearTimeout(timer) }
  }, [key, id, percent, attempt])
  const ready = key && preview?.key === key && preview.data
  function select(value) {
    const next = items.find(item => String(item.id) === value)
    setId(next?.id || '')
    setPercent(String(next?.percent ?? ''))
    setPreview(null)
    setFailure(false)
  }
  async function save(event) {
    event.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    setFailure(false)
    try { await api.saveSplit(id, Number(percent), ready.balance); await onSaved() }
    catch { setFailure(true); setBusy(false); setPreview(null); setAttempt(n => n + 1) }
  }
  return <form onSubmit={save} className="space-y-3 rounded-xl border p-3">
    <fieldset disabled={busy} className="min-w-0 space-y-3">
      <legend className="font-semibold">{t('split.edit')}</legend>
      <label className="block text-sm">{t('split.operation')}
        <select className="block w-full min-w-0 rounded-lg border p-2" value={id} onChange={e => select(e.target.value)}>
          <option value="">{t('split.choose')}</option>
          {items.map(item => <option key={item.id} value={item.id}>
            {item.date} · {transactionListLabel({ description: item.label })} · {money(item.gross)} · {report.members[item.payer]}
          </option>)}
        </select>
      </label>
      {row && <>
        <p>{t('split.paidBy', { name: report.members[row.payer], amount: money(row.gross) })}</p>
        <label className="block">{t('split.percent', { name: report.members[report.first] })}
          <input required inputMode="numeric" type="number" min="0" max="100" step="1" value={percent}
            onChange={e => { setPercent(e.target.value); setPreview(null) }}
            className="ml-2 w-20 rounded-lg border p-2" /></label>
        {valid && <div>
          <p>{report.members[report.first]} · {percent} % · {money(firstShare)}</p>
          <p>{report.members[report.second]} · {100 - Number(percent)} % · {money(row.gross - firstShare)}</p>
        </div>}
        {ready && <div aria-live="polite">
          <p>{t('split.claim', { name: report.members[row.payer === report.first ? report.second : report.first], amount: money(ready.claim) })}</p>
          <p className="font-semibold">{t('split.after', { balance: direction(ready.balance) })}</p>
        </div>}
        {key && preview?.key === key && preview.error &&
          <button type="button" className="hit underline" onClick={() => { setPreview(null); setAttempt(n => n + 1) }}>{t('months.btn_retry')}</button>}
      </>}
      {failure && <p role="alert">{t('month_detail.update_failed')}</p>}
      <div className="flex flex-wrap gap-3">
        <button disabled={!ready} className="cw-primary disabled:opacity-50">{t('split.save')}</button>
        <button type="button" className="hit underline" onClick={onClose}>{t('month_detail.cancel')}</button>
      </div>
    </fieldset>
  </form>
}
