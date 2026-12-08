import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import MonthForm from '../components/MonthForm'

export default function CurrentMonthPage({ tab }) {
  const { t } = useTranslation()
  const { config } = useAuth()
  const navigate = useNavigate()
  const [months, setMonths] = useState(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    let active = true
    api.getMonths().then(rows => { if (active) setMonths(rows) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [attempt])

  if (failed) return <div className="p-6 space-y-3">
    <p role="alert">{t('months.load_error_title')}</p>
    <button className="hit underline" onClick={() => { setFailed(false); setAttempt(n => n + 1) }}>{t('months.btn_retry')}</button>
  </div>
  if (!months) return <p role="status" className="p-6">…</p>
  const now = new Date()
  const month = months.find(m => m.year === now.getFullYear() && m.month === now.getMonth() + 1) ?? months[0]
  const destination = id => `/months/${id}?tab=${tab}`
  if (month) return <Navigate replace to={destination(month.id)} />
  return <section className="max-w-md mx-auto p-6 space-y-4">
    <h1 className="text-xl font-semibold">{t('design.home')}</h1>
    <p>{t('months.empty_hint')}</p>
    <button className="hit rounded-xl bg-violet-600 px-4 py-2 text-white" onClick={() => setCreating(true)}>
      {t('months.btn_first_month')}
    </button>
    <MonthForm open={creating} config={config} onClose={() => setCreating(false)}
      onCreated={created => navigate(destination(created.id), { replace: true })} />
  </section>
}
