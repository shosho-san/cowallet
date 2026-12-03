import { useTranslation } from 'react-i18next'
import { useEffect, useRef, useState } from 'react'

function searchKey(value = '') {
  return (value || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '')
}

function BankLogo({ bank }) {
  const [failedUrl, setFailedUrl] = useState(null)
  const name = bank.name || bank.full_name || ''
  const src = bank.logo || bank.group?.logo
  if (src && src !== failedUrl) {
    return <img src={src} alt="" width={32} height={32} loading="lazy"
      referrerPolicy="no-referrer" onError={() => setFailedUrl(src)}
      className="w-8 h-8 rounded-lg object-contain shrink-0 bg-slate-50" />
  }
  const initials = name.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('').toUpperCase()
  return <span aria-hidden="true" className="w-8 h-8 rounded-lg bg-slate-100 text-slate-600 flex items-center justify-center shrink-0 text-xs font-semibold">{initials}</span>
}

// Bank picker modal : pays, recherche, puis la banque à connecter
export default function BankPickerModal({ bankStatus, setShowBankPicker, aspsps, aspspsLoading, aspspCountry, changeAspspCountry, aspspSearch, setAspspSearch, handleBankConnect }) {
  const { t } = useTranslation()
  const dialogRef = useRef(null)
  useEffect(() => {
    const dialog = dialogRef.current
    dialog.showModal()
    return () => dialog.close()
  }, [])

  const query = searchKey(aspspSearch)
  const available = aspsps.filter(b => {
    const name = b.name || b.full_name || ''
    return [b.name, b.full_name].some(value => searchKey(value).includes(query)) &&
      !bankStatus?.connections?.some(conn => conn.country === aspspCountry && conn.provider_name === name)
  })
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="bank-picker-title"
      onCancel={() => setShowBankPicker(false)}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto mb-0 h-[85vh] supports-[height:100dvh]:h-[85dvh] w-full max-h-none max-w-none rounded-t-3xl bg-white pb-safe open:flex flex-col sm:inset-y-0 sm:my-auto sm:max-w-md sm:rounded-3xl backdrop:bg-black/40 backdrop:backdrop-blur-sm"
    >
      <div className="px-5 pt-5 pb-3 border-b border-slate-100 flex items-center justify-between shrink-0">
        <div>
          <h2 id="bank-picker-title" className="font-bold text-slate-800">{t('settings.bank_picker_title')}</h2>
          <p className="text-xs text-slate-400 mt-0.5">{t('settings.bank_picker_subtitle')}</p>
        </div>
        <button aria-label={t('settings.btn_cancel')} onClick={() => setShowBankPicker(false)} className="w-8 h-8 rounded-full bg-slate-100 flex items-center justify-center text-slate-500 hover:bg-slate-200 transition">
          <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="currentColor" className="w-4 h-4">
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div className="px-4 py-3 border-b border-slate-100 shrink-0 space-y-2">
        <div className="flex flex-wrap gap-2">
          {['FR', 'BE', 'ES', 'DE', 'IT', 'NL', 'PT'].map(c => (
            <button
              key={c}
              aria-pressed={aspspCountry === c}
              onClick={() => changeAspspCountry(c)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition ${aspspCountry === c ? 'bg-violet-600 text-white' : 'bg-slate-100 text-slate-600'}`}
            >
              {c}
            </button>
          ))}
        </div>
        <input
          aria-label={t('settings.bank_search_placeholder')}
          value={aspspSearch}
          onChange={e => setAspspSearch(e.target.value)}
          placeholder={t('settings.bank_search_placeholder')}
          className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-sm text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-violet-500"
        />
      </div>

      <div className="min-h-0 overflow-y-auto overscroll-contain flex-1">
        {aspspsLoading ? (
          <div className="flex items-center justify-center py-12">
            <div className="w-8 h-8 border-4 border-violet-200 border-t-violet-600 rounded-full animate-spin" />
          </div>
        ) : (
          <div className="divide-y divide-slate-50">
            {available.map((b) => (
                <button
                  key={aspspCountry + ':' + (b.name || b.full_name)}
                  onClick={() => handleBankConnect(b.name || b.full_name)}
                  className="w-full flex items-center gap-3 px-5 py-3.5 hover:bg-violet-50 active:bg-violet-100 transition text-left"
                >
                  <BankLogo bank={b} />
                  <span className="text-sm font-medium text-slate-800 truncate">{b.name || b.full_name}</span>
                </button>
              ))
            }
            {!aspspsLoading && available.length === 0 && (
              <p className="text-center text-slate-400 text-sm py-8">{t('settings.bank_no_results')}</p>
            )}
          </div>
        )}
      </div>
    </dialog>
  )
}
