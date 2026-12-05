import { useLayoutEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { createPortal } from 'react-dom'

export default function BottomSheet({ open, onClose, title, children, footer }) {
  const { t } = useTranslation()
  const frameRef = useRef(null)

  useLayoutEffect(() => {
    if (!open) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    // Sur mobile, le clavier peut réduire la zone visible sans redimensionner la page.
    const viewport = window.visualViewport
    const frame = frameRef.current
    function fitVisibleViewport() {
      frame.style.top = `${viewport.offsetTop}px`
      frame.style.height = `${viewport.height}px`
    }
    if (viewport) {
      fitVisibleViewport()
      viewport.addEventListener('resize', fitVisibleViewport)
      viewport.addEventListener('scroll', fitVisibleViewport)
    }
    return () => {
      document.body.style.overflow = previousOverflow
      viewport?.removeEventListener('resize', fitVisibleViewport)
      viewport?.removeEventListener('scroll', fitVisibleViewport)
      frame.style.removeProperty('top')
      frame.style.removeProperty('height')
    }
  }, [open])

  if (!open) return null

  return createPortal(
    <>
      {/* Backdrop */}
      <div
        className={`fixed inset-0 bg-black/40 backdrop-blur-sm z-[60] transition-opacity duration-300 ${
          open ? 'opacity-100' : 'opacity-0 pointer-events-none'
        }`}
        onClick={onClose}
      />

      {/* Sheet : bottom sur mobile, modale centrée sur desktop ; au-dessus de la barre du bas (z-50) */}
      <div
        ref={frameRef}
        className={`fixed inset-0 z-[70] flex items-end justify-center lg:items-center ${
          open ? 'pointer-events-auto' : 'pointer-events-none'
        }`}
        onClick={onClose}
      >
        <div
          className={`flex max-h-[85%] w-full max-w-lg flex-col overflow-hidden bg-white shadow-2xl transition-all duration-300
            rounded-t-3xl lg:rounded-3xl
            ${open
              ? 'translate-y-0 opacity-100 lg:scale-100'
              : 'translate-y-full opacity-0 lg:translate-y-0 lg:scale-95'
            }
          `}
          onClick={e => e.stopPropagation()}
        >
          {/* Handle mobile uniquement */}
          <div className="flex shrink-0 justify-center pt-3 pb-1 lg:hidden">
            <div className="w-10 h-1 bg-slate-200 rounded-full" />
          </div>

          {title && (
            <div className="flex shrink-0 items-center justify-between px-5 py-4 border-b border-slate-100">
              <h3 className="font-semibold text-slate-900">{title}</h3>
              <button
                type="button"
                aria-label={t('common.close')}
                onClick={onClose}
                className="hit w-8 h-8 rounded-full bg-slate-100 flex items-center justify-center hover:bg-slate-200 active:bg-slate-200 transition"
              >
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="currentColor" className="w-4 h-4 text-slate-500">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
          )}

          <div className="min-h-0 overflow-y-auto overscroll-contain pt-4">
            {children}
          </div>
          {footer && <div className="shrink-0 border-t bg-white px-4 pt-2 pb-safe">{footer}</div>}
        </div>
      </div>
    </>,
    document.body
  )
}
