import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useFmt } from '../../hooks/useFmt'
import { todayInParis } from './followUpDate'
import { dayLabel, transactionListLabel } from './transactions'

const inputClass = 'mt-1 block w-full min-h-11 rounded-lg border px-3 py-2'
const fields = { company: 120, contact: 200, reference: 120, notes: 2000 }

export default function ReimbursementCase({ caseId, monthId }) {
  const { t, i18n } = useTranslation()
  const fmt = useFmt()
  const [params] = useSearchParams()
  const [data, setData] = useState()
  const [attempt, setAttempt] = useState(0)
  const [mode, setMode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const requestId = useRef(null)
  const inputLock = useRef(false)
  const today = todayInParis()
  const label = key => t('caseFile.' + key)
  const dateText = value => dayLabel(value, i18n.language, '—')
  useEffect(() => {
    let active = true
    api.reimbursementCase(caseId).then(value => { if (active) setData(value) })
      .catch(() => { if (active) setData(null) })
    return () => { active = false }
  }, [caseId, attempt])
  const back = new URLSearchParams(params)
  back.delete('case')
  if (!back.has('recipient') && data) back.set('recipient', data.joint ? 'joint' : String(data.payer ?? 'unassigned'))

  function openForm(value) {
    requestId.current = value === 'follow' ? crypto.randomUUID() : null
    setError('')
    setMode(value)
  }
  async function submit(event) {
    event.preventDefault()
    if (inputLock.current) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if ('next_follow_up' in values) values.next_follow_up ||= null
    inputLock.current = true
    setBusy(true)
    setError('')
    try {
      const updated = mode === 'follow'
        ? await api.recordCaseFollowUp(caseId, { ...values, version: data.version, request_key: requestId.current })
        : await api.saveReimbursementCase(caseId, { ...values, version: data.version })
      setData(updated)
      setMode('')
    } catch (e) {
      setError(e.message.includes('Case changed') ? 'conflict' : 'saveFailed')
    } finally {
      inputLock.current = false
      setBusy(false)
    }
  }

  return <section className="cw-overview space-y-4">
    <Link className="hit text-sm underline" to={`/months/${monthId}?${back}`}>← {t('dashboard.title')}</Link>
    {data === undefined ? <p role="status">…</p> : data === null
      ? <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
      : <>
        <h1 className="cw-title">{transactionListLabel({ description: data.label }) || label('open')}</h1>
        <div className="cw-feature">
          <h2>{data.remaining ? t('dashboard.totalDue') : label('settled')}</h2>
          <p className="cw-number">{fmt(data.remaining / 100)}</p>
          <p>{label('advanced')} · {fmt(data.gross / 100)}　{label('received')} · {fmt((data.gross - data.remaining) / 100)}</p>
        </div>
        <Link className="hit text-sm underline" to={`/months/${data.month_id}?tab=transactions&transaction=${data.id}`}>
          {label('transaction')} · {dateText(data.date)} →
        </Link>
        <section className="cw-disclosure space-y-2 py-3">
          <h2 className="font-semibold">{label('info')}</h2>
          <dl>{Object.keys(fields).filter(key => data[key]).map(key => <div key={key} className="py-1">
            <dt className="text-xs">{label(key)}</dt><dd className="whitespace-pre-line break-words">{data[key]}</dd>
          </div>)}</dl>
          {data.remaining > 0 && <p>{label('next')} · {data.next_follow_up ? dateText(data.next_follow_up) : label('unscheduled')}</p>}
          {!mode && <button className="hit underline" onClick={() => openForm('info')}>{label('edit')}</button>}
        </section>
        {!mode && data.remaining > 0 && <button className="cw-primary" onClick={() => openForm('follow')}>{label('record')}</button>}
        {mode && <form onSubmit={submit} className="cw-disclosure space-y-3 py-3">
          <fieldset disabled={busy} className="space-y-3">
            <legend className="font-semibold">{label(mode === 'info' ? 'info' : 'record')}</legend>
            {mode === 'info' ? Object.entries(fields).map(([key, limit]) => <label key={key} className="block">
              {label(key)}
              {key === 'notes' ? <textarea name={key} defaultValue={data[key]} maxLength={limit} className={inputClass} />
                : <input name={key} defaultValue={data[key]} maxLength={limit} className={inputClass} />}
            </label>) : <>
              <label className="block">{label('doneOn')}<input className={inputClass} name="date_done" type="date" defaultValue={today} max={today} required /></label>
              <label className="block">{label('method')}<select className={inputClass} name="method">
                {['email', 'phone', 'portal', 'other'].map(key => <option key={key} value={key}>{label(key)}</option>)}
              </select></label>
              <label className="block">{label('outcome')}<textarea className={inputClass} name="note" maxLength={1000} required /></label>
            </>}
            {data.remaining > 0 && <label className="block">{label('next')}
              <input name="next_follow_up" type="date" defaultValue={mode === 'info' ? data.next_follow_up || '' : ''} className={inputClass} />
            </label>}
            <div className="flex flex-wrap gap-3"><button className="cw-primary" type="submit">{t('repay.save')}</button>
              <button type="button" className="hit underline" onClick={() => openForm('')}>{t('month_detail.cancel')}</button></div>
          </fieldset>
          {error && <p role="alert">{label(error)} {error === 'conflict' &&
            <button type="button" className="hit underline" onClick={() => { openForm(''); setAttempt(n => n + 1) }}>{label('reload')}</button>}</p>}
        </form>}
        <section className="cw-disclosure space-y-2 py-3"><h2 className="font-semibold">{label('history')}</h2>
          {!data.history.length && <p>{label('noHistory')}</p>}
          {[...data.history].reverse().sort((a, b) => b.date.localeCompare(a.date)).map(entry => <article key={entry.id} className="border-t py-2">
            <strong>{dateText(entry.date)} · {label(entry.method)}</strong><small className="block">{entry.actor}</small>
            <p className="whitespace-pre-line break-words">{entry.note}</p>
          </article>)}
        </section>
      </>}
  </section>
}
