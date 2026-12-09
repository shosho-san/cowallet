import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import SpendingOverview from './SpendingOverview'
import PendingReimbursements from './PendingReimbursements'

export default function MonthOverview({ month, stationery = false }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [recent, setRecent] = useState()
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    api.getMonthSpending(month.id).then(data => { if (active) setRecent(data) })
      .catch(() => { if (active) setRecent(null) })
    return () => { active = false }
  }, [month.id, attempt])
  const link = tab => `/months/${month.id}?tab=${tab}`
  const retry = <button className="hit underline" onClick={() => setAttempt(n => n + 1)}>{t('months.btn_retry')}</button>
  return <section className="cw-overview space-y-4">
    <PendingReimbursements monthId={month.id} compact />
    {recent ? <SpendingOverview key={month.id} month={month} data={recent} stationery={stationery} userId={user?.userId} />
      : recent === null ? retry : <p role="status">…</p>}
    <div className="flex flex-wrap gap-4 text-sm underline">
      <Link className="hit" to={link('charges')}>{t('design.openForecast')}</Link>
      <Link className="hit" to="/history">{t('nav.history')}</Link>
      <Link className="hit" to="/search">{t('search.title')}</Link>
      <Link className="hit" to="/settings">{t('nav.settings')}</Link>
    </div>
  </section>
}

