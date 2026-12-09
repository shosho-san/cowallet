import { useState } from 'react'
import clementines from '../../assets/december-clementines.webp'
import MonthPicker from './MonthPicker'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

export default function MonthHeader({ month, prevMonth, nextMonth, months, onMonthsChanged, stationery = false }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [picking, setPicking] = useState(false)
  const [params] = useSearchParams()
  const tab = params.get('tab')
  const suffix = tab ? `?tab=${encodeURIComponent(tab)}` : ''
  return (
    <div className="cw-month-header sticky top-0 z-20 bg-gradient-to-r from-violet-600 to-indigo-600 safe-top px-4 pb-3 lg:pb-4">
      <div className="cw-month-bar max-w-6xl mx-auto lg:px-6 flex items-center gap-2 sm:gap-3 lg:gap-4">
        {stationery && <>
          <span className="cw-paper-brand">Le Panier de Sous</span>
          <img className="cw-paper-stamp" src={clementines} width="190" height="140" alt="" />
        </>}
        {/* Navigation mois */}
        <div className="cw-month-controls flex-1 min-w-0 flex items-center justify-center lg:justify-start gap-1.5 sm:gap-2">
          <button
            onClick={() => prevMonth && navigate(`/months/${prevMonth.id}${suffix}`)}
            disabled={!prevMonth}
            className="w-10 h-10 rounded-full bg-white/20 flex items-center justify-center active:bg-white/30 transition disabled:opacity-30 shrink-0"
            aria-label={t('month_detail.aria_prev_month')}
          >
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="white" className="w-4 h-4">
              <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
            </svg>
          </button>
          <h1 className="min-w-0 text-base sm:text-xl font-bold text-white text-center">
            <button type="button" className="min-h-11" onClick={() => setPicking(true)}
              aria-label={t('month_detail.choose_month') + ' · ' + month.label}>
              {month.label} <span aria-hidden="true">▾</span>
            </button>
          </h1>
          <button
            onClick={() => nextMonth && navigate(`/months/${nextMonth.id}${suffix}`)}
            disabled={!nextMonth}
            className="w-10 h-10 rounded-full bg-white/20 flex items-center justify-center active:bg-white/30 transition disabled:opacity-30 shrink-0"
            aria-label={t('month_detail.aria_next_month')}
          >
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="white" className="w-4 h-4">
              <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
            </svg>
          </button>
        </div>

        <button type="button" className="cw-month-settings min-h-11 text-xs text-white underline" onClick={() => navigate('/settings')} aria-label={t('nav.settings')}>
          {stationery ? <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round">
            <path d="m9.5 3 .7-1h3.6l.7 2 2 .9 2-.4 1.8 3.1-1.3 1.6.2 2.4 1.5 1.5-1.4 3.3-2.1-.1-1.8 1.4-.4 2.1-3.6.6-1-1.9-2.2-.6-1.9.9L4 18.1l.8-2-.7-2.2-1.9-1 .6-3.5 2.1-.5 1.4-1.8-.2-2.1 3.4-1.4Z" />
            <circle cx="12" cy="11.5" r="3" />
          </svg> : t('nav.settings')}
        </button>

      </div>
      {picking && <MonthPicker month={month} months={months} onClose={() => setPicking(false)}
        onChoose={id => { setPicking(false); navigate(`/months/${id}${suffix}`) }}
        onMonthsChanged={onMonthsChanged} />}
    </div>
  )
}
