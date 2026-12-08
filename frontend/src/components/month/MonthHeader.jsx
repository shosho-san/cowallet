import { useState } from 'react'
import MonthPicker from './MonthPicker'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

// Header : sticky sur mobile : retour, mois précédent / suivant
export default function MonthHeader({ month, prevMonth, nextMonth, months, onMonthsChanged }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [picking, setPicking] = useState(false)
  const [params] = useSearchParams()
  const tab = params.get('tab')
  const suffix = tab ? `?tab=${encodeURIComponent(tab)}` : ''
  return (
    <div className="sticky top-0 z-20 bg-gradient-to-r from-violet-600 to-indigo-600 safe-top px-4 pb-3 lg:pb-4">
      <div className="max-w-6xl mx-auto lg:px-6 flex items-center gap-2 sm:gap-3 lg:gap-4">
        {/* Navigation mois */}
        <div className="flex-1 min-w-0 flex items-center justify-center lg:justify-start gap-1.5 sm:gap-2">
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

        <button type="button" className="min-h-11 text-xs text-white underline" onClick={() => navigate('/settings')}>{t('nav.settings')}</button>

      </div>
      {picking && <MonthPicker month={month} months={months} onClose={() => setPicking(false)}
        onChoose={id => { setPicking(false); navigate(`/months/${id}${suffix}`) }}
        onMonthsChanged={onMonthsChanged} />}
    </div>
  )
}
