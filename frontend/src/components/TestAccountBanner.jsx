import { useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../context/AuthContext'
import { leaveTestSession, testingAccount } from '../session'

export default function TestAccountBanner() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const banner = useRef(null)

  useLayoutEffect(() => {
    if (!banner.current) return
    const root = document.documentElement
    const resize = () => root.style.setProperty('--test-banner-height', banner.current.offsetHeight + 'px')
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(banner.current)
    return () => {
      observer.disconnect()
      root.style.removeProperty('--test-banner-height')
    }
  }, [user])

  if (!testingAccount || !user) return null
  return (
    <div ref={banner} className="cw-test-banner flex flex-wrap items-center justify-center gap-x-4 bg-amber-100 px-3 text-amber-950 border-b-2 border-amber-700">
      <div role="alert" className="min-w-0 break-words py-1 text-sm">
        <strong>{t('testAccount.active', { name: user.displayName, login: user.username })}</strong>
        <p>{t('testAccount.realChanges')}</p>
      </div>
      <button type="button" onClick={leaveTestSession} className="min-h-11 px-2 text-sm font-bold underline">
        {t('testAccount.leave')}
      </button>
    </div>
  )
}
