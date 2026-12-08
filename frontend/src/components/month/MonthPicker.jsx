import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../api'
import { useAuth } from '../../context/AuthContext'
import { useArm } from '../../hooks/useArm'
import BottomSheet from '../BottomSheet'
import MonthForm from '../MonthForm'

export default function MonthPicker({ month, months, onClose, onChoose, onMonthsChanged }) {
  const { t } = useTranslation()
  const { config } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState('choose')
  const [selected, setSelected] = useState([])
  const [armed, confirm] = useArm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const selecting = mode === 'delete'
  const selectionKey = selected.join(',')

  async function removeSelected() {
    if (!selected.length || busy || !confirm(selectionKey)) return
    setBusy(true)
    setError('')
    try {
      await api.deleteMonths(selected)
      onClose()
      if (selected.includes(month.id)) navigate('/home', { replace: true })
      else await onMonthsChanged()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  if (mode === 'create') return <MonthForm open config={config}
    onCreated={created => onChoose(created.id)} onClose={() => setMode('choose')} />

  return <BottomSheet open title={t(selecting ? 'months.select_months' : 'month_detail.choose_month')}
    onClose={busy ? () => {} : onClose}>
    <div className="space-y-2 px-4 pb-6">
      {months.map(item => selecting
        ? <label key={item.id} className="flex items-center gap-3 min-h-11">
            <input type="checkbox" checked={selected.includes(item.id)} disabled={busy}
              onChange={event => setSelected(event.target.checked ? [...selected, item.id] : selected.filter(id => id !== item.id))} />
            {item.label}
          </label>
        : <button key={item.id} className="block w-full text-left min-h-11" aria-current={item.id === month.id ? 'date' : undefined}
            onClick={() => onChoose(item.id)}>{item.label}{item.id === month.id && ' ✓'}</button>)}
      {selecting ? <div className="flex flex-wrap gap-4 border-t pt-2">
        <button className="hit underline" disabled={busy} onClick={() => { setSelected([]); setMode('choose'); setError('') }}>
          {t('months.cancel')}
        </button>
        <button className="hit text-red-700" disabled={busy || !selected.length} onClick={removeSelected}>
          {busy ? t('months.deleting') : t(armed === selectionKey ? 'months.confirm_delete_btn' : 'months.delete_btn', { count: selected.length })}
        </button>
        {error && <p role="alert">{error}</p>}
      </div> : <div className="flex flex-wrap gap-4 border-t pt-2">
        <button className="hit underline" onClick={() => setMode('create')}>{t('months.aria_new_month')}</button>
        <button className="hit underline" onClick={() => setMode('delete')}>{t('months.select_months')}</button>
      </div>}
    </div>
  </BottomSheet>
}
