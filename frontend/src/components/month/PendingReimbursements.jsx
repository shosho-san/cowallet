import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useFmt } from '../../hooks/useFmt'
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
  const shared = (report?.outstanding_shared || []).filter(row => String(row.payer) === selected)
  const sum = rows => rows.reduce((total, row) => total + row.remaining, 0)
  const total = fmt((sum(advances) + sum(shared)) / 100)
  const status = report === null
    ? <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
    : <p role="status">…</p>

  if (compact) return <section className="cw-disclosure py-2">
    <Link className="cw-ledger" to={`/months/${monthId}?tab=pending`}>
      <span><strong className="cw-title block">{title}</strong>
        <small>{names.has(selected) ? t('dashboard.dueTo', { name: names.get(selected) }) : t('dashboard.openSheet')}</small></span>
      <strong className="shrink-0 tabular-nums">{report && total} →</strong>
    </Link>
    {!report && status}
  </section>

  function rowsSection(rows, label, betweenMembers) {
    if (!rows.length) return null
    return <section className="cw-disclosure space-y-1 py-2">
      <h2 className="flex items-baseline justify-between gap-2 font-semibold">{label}<span>{fmt(sum(rows) / 100)}</span></h2>
      {rows.map(row => {
        const account = betweenMembers
          ? report.members[row.payer === report.first ? report.second : report.first] + ' → ' + names.get(selected)
          : row.account
        return <Link key={row.id} className="cw-ledger" to={`/months/${row.month_id}?tab=transactions&transaction=${row.id}`}>
          <span className="min-w-0"><strong className="block break-words">
            {transactionListLabel({ description: row.label }) || t('month_detail.missing_merchant')}
          </strong><small>{[dayLabel(row.date, i18n.language, t('month_detail.missing_date')), account].filter(Boolean).join(' · ')}</small></span>
          <strong className="shrink-0 tabular-nums">{fmt(row.remaining / 100)}</strong>
        </Link>
      })}
    </section>
  }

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
      {rowsSection(advances, t('dashboard.external'), false)}
      {rowsSection(shared, t('dashboard.shared'), true)}
      {!advances.length && !shared.length && <p>{t('dashboard.empty')}</p>}
      <Link className="hit text-sm underline" to={`/months/${monthId}?tab=reimbursements`}>{t('design.together')} →</Link>
    </> : status}
  </section>
}
