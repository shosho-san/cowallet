import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
import { todayInParis } from './followUpDate'
import { dayLabel, transactionListLabel } from './transactions'

function recipient(row) {
  if (row.joint) return 'joint'
  return row.payer == null ? 'unassigned' : String(row.payer)
}

export default function PendingReimbursements({ monthId, compact = false }) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const fmt = useFmt()
  const [params, setParams] = useSearchParams()
  const [report, setReport] = useState()
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    setReport(undefined)
    api.reimbursements(monthId).then(value => { if (active) setReport(value) })
      .catch(() => { if (active) setReport(null) })
    return () => { active = false }
  }, [monthId, attempt])

  const home = `/months/${monthId}?tab=overview`
  const title = t('dashboard.title')
  const external = report?.outstanding || []
  const names = new Map(Object.entries(report?.members || {}))
  for (const scope of ['joint', 'unassigned']) {
    if (external.some(row => recipient(row) === scope)) names.set(scope, t('net.' + scope))
  }
  const requested = compact ? null : params.get('recipient')
  const selected = names.has(requested) ? requested : String(user?.userId ?? report?.first)
  const advances = external.filter(row => recipient(row) === selected)
  const today = todayInParis()
  const isDue = row => row.next_follow_up && row.next_follow_up <= today
  const due = advances.filter(isDue).sort((a, b) => a.next_follow_up.localeCompare(b.next_follow_up))
  const other = advances.filter(row => !isDue(row))
  const total = fmt(advances.reduce((sum, row) => sum + row.remaining, 0) / 100)
  const status = report === null
    ? <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
    : <p role="status">…</p>

  function renderRows(rows) {
    return <ul className="divide-y">
      {rows.map(row => (
        <li key={row.id}>
          <Link className="cw-ledger min-h-11" to={`/months/${monthId}?tab=pending&recipient=${selected}&case=${row.id}`}>
            <span className="min-w-0">
              <strong className="block break-words">
                {transactionListLabel({ description: row.label }) || t('month_detail.missing_merchant')}
              </strong>
              <small>{[row.company, dayLabel(row.date, i18n.language, t('month_detail.missing_date')), row.account].filter(Boolean).join(' · ')}</small>
              {row.next_follow_up && <small className={'block' + (isDue(row) ? ' font-semibold' : '')}>
                {t('caseFile.next')} · {dayLabel(row.next_follow_up, i18n.language, '—')}
              </small>}
            </span>
            <strong className="shrink-0 tabular-nums">{fmt(row.remaining / 100)} <span aria-hidden="true">›</span></strong>
          </Link>
        </li>
      ))}
    </ul>
  }

  if (compact) return <section className="cw-pending-summary cw-disclosure py-2">
    <Link className="cw-ledger" to={`/months/${monthId}?tab=pending`}>
      <span><strong className="cw-title block">{title}</strong>
        <small>{names.has(selected) ? t('dashboard.dueTo', { name: names.get(selected) }) : t('dashboard.openSheet')}</small></span>
      <strong className="cw-pending-total shrink-0 tabular-nums">{report && total} <span aria-hidden="true">→</span></strong>
    </Link>
    {due.length > 0 && <p className="cw-pending-due text-sm font-semibold">{t('caseFile.dueCount', { count: due.length })}</p>}
    {report ? (advances.length ? renderRows([...due, ...other]) : <p>{t('dashboard.empty')}</p>) : status}
  </section>

  return <section className="cw-overview space-y-4">
    <Link className="hit text-sm underline" to={home}>← {t('design.home')}</Link>
    <h1 className="cw-title">{title}</h1>
    {report ? <>
      <label className="block font-semibold">{t('dashboard.recipient')}
        <select className="ml-2 max-w-full rounded-lg border p-2" value={selected} onChange={event => {
          const next = new URLSearchParams(params)
          next.set('recipient', event.target.value)
          setParams(next, { replace: true })
        }}>
          {Array.from(names, ([key, name]) => <option value={key} key={key}>{name}</option>)}
        </select>
      </label>
      <div className="cw-feature"><h2>{t('dashboard.totalDue')}</h2><p className="cw-number">{total}</p></div>
      {[[t('caseFile.due'), due], [t('dashboard.external'), other]].map(([heading, rows]) => rows.length > 0 &&
        <section key={heading} className="cw-disclosure space-y-1 py-2">
          <h2 className="font-semibold">{heading}</h2>
          {renderRows(rows)}
        </section>)}
      {!advances.length && <p>{t('dashboard.empty')}</p>}
    </> : status}
  </section>
}
