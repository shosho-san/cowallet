import { useTranslation } from 'react-i18next'

export default function PaypalDetail({ tx }) {
  const { t, i18n } = useTranslation()
  if (!tx.paypal_date) return null
  const format = iso => new Date(iso + 'T00:00:00').toLocaleDateString(i18n.language, { day: 'numeric', month: 'long' })
  return <span className="block text-xs text-slate-600">{t('month_detail.paypal_detail', {
    paid: format(tx.paypal_date), booked: format(tx.date), bank: tx.source_provider || tx.account_name,
  })}</span>
}
