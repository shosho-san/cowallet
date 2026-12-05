import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { api } from '../api'

export default function CurrentMonthPage({ tab }) {
  const [months, setMonths] = useState(null)
  useEffect(() => {
    let active = true
    api.getMonths().then(rows => { if (active) setMonths(rows) })
      .catch(() => { if (active) setMonths([]) })
    return () => { active = false }
  }, [])
  if (!months) return <p role="status" className="p-6">…</p>
  const now = new Date()
  const month = months.find(m => m.year === now.getFullYear() && m.month === now.getMonth() + 1) ?? months[0]
  return <Navigate replace to={month ? `/months/${month.id}?tab=${tab}` : '/months'} />
}
