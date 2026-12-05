import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useFmt } from '../../hooks/useFmt'
import { api } from '../../api'

export default function JointForecast({ monthId, value, onChange }) {
  const { t } = useTranslation()
  const fmt = useFmt()
  const [editing, setEditing] = useState(null)
  const [amount, setAmount] = useState('')
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  if (!value) return null
  const money = cents => fmt(cents / 100)
  const valid = /^\d{1,9}([.,]\d{1,2})?$/.test(amount)
  async function save(event) {
    event.preventDefault()
    if (!valid || saving) return
    setSaving(true)
    try {
      const cents = Math.round(Number(amount.replace(',', '.')) * 100)
      const forecast = await api.setMonthlyContribution(monthId, editing, cents)
      onChange(forecast)
      setEditing(null)
    } catch { setFailed(true) }
    finally { setSaving(false) }
  }
  const Container = onChange ? 'section' : 'details'
  return <Container className="rounded-2xl border bg-white p-4 space-y-3">
    {onChange ? <>
      <h2 className="font-semibold">{t('joint.title')}</h2>
      <p className="cw-number">{money(value.planned)}</p>
    </> : <summary className="cursor-pointer font-semibold">
      {t('joint.title')} · {money(value.planned)}
      <span className="block text-sm font-normal">{t('joint.paid', { amount: money(value.received) })}</span>
    </summary>}
    <dl className="grid grid-cols-2 gap-3 text-sm">
      {['received', 'spent', 'remaining'].map(key => <div key={key}>
        <dt>{t('joint.' + key)}</dt><dd className="font-semibold tabular-nums">{money(value[key])}</dd>
      </div>)}
    </dl>
    {value.members.map(person => <div className="border-t pt-2 text-sm" key={person.id}>
      <div className="flex items-center justify-between gap-2">
        <span><strong>{person.name}</strong> · {t('joint.expected', { amount: money(person.planned) })}</span>
        {onChange && <button type="button" className="min-h-11 underline" disabled={saving}
          aria-label={t('joint.changeFor', { name: person.name })} onClick={() => {
            setEditing(person.id); setAmount(String(person.planned / 100)); setFailed(false)
          }}>{t('joint.adjust')}</button>}
      </div>
      <p>{person.received > 0 ? t('joint.paid', { amount: money(person.received) })
        : person.planned > 0 ? t('joint.waiting') : t('joint.zero')}
        {person.debit_seen && person.received < person.planned && ' · ' + t('joint.sent')}</p>
      {person.received > 0 && person.received < person.planned &&
        <p>{t('joint.stillDue', { amount: money(person.planned - person.received) })}</p>}
      {editing === person.id && <form onSubmit={save} className="flex flex-wrap gap-2 items-center pt-2">
        <label>{t('joint.monthAmount')}<input className="ml-1 rounded-lg border p-2 w-28" required
          inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} /></label>
        <button type="submit" className="cw-primary" disabled={!valid || saving}>{t('repay.save')}</button>
        <button type="button" disabled={saving} onClick={() => setEditing(null)}>{t('month_detail.cancel')}</button>
        {failed && <p role="alert">{t('month_detail.update_failed')}</p>}
      </form>}
    </div>)}
    {value.unidentified > 0 && <p className="text-sm">{t('joint.unidentified', { amount: money(value.unidentified) })}</p>}
  </Container>
}
