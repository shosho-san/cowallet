import { useTranslation } from 'react-i18next'

export default function BankDetails({ details, paypal = false, sepa, original }) {
  const { t, i18n } = useTranslation()
  const entries = Object.entries(details || {})
  const mandateFields = sepa ? [
    ['ics', sepa.ics], ['rum', sepa.rum], ['sdr', sepa.sdr], ['original', original],
  ].filter(([, value]) => value) : []
  if (!entries.length && !mandateFields.length) return null
  return (
    <details className="px-4 pb-2 text-sm">
      <summary className="cursor-pointer py-2 font-medium text-violet-700">{t(paypal ? 'bank_details.paypal_title' : 'bank_details.title')}</summary>
      <dl className="space-y-2 py-1">
        {mandateFields.map(([key, value]) => <div key={key}>
          <dt className="text-xs text-slate-500">{t('sepa.' + key)}</dt>
          <dd className="whitespace-pre-line break-words text-slate-800">{value}</dd>
        </div>)}
        {entries.map(([field, value]) => {
          let display = value
          if (field.endsWith('_date') && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value))) {
            display = new Date(value).toLocaleDateString(i18n.language, { timeZone: 'UTC' })
          } else if (['credit_debit_indicator', 'status'].includes(field) && ['DBIT', 'CRDT', 'BOOK'].includes(value)) {
            display = t('bank_details.' + value)
          }
          const labelKey = 'bank_details.' + field.replaceAll('.', '_')
          const fallbackLabel = field.split('.').map(part =>
            t('bank_detail_parts.' + part, { defaultValue: part.replaceAll('_', ' ') })
          ).join(' · ')
          return <div key={field}>
            <dt className="text-xs text-slate-500">{t(labelKey, { defaultValue: fallbackLabel })}</dt>
            <dd className="whitespace-pre-line break-words text-slate-800">{display}</dd>
          </div>
        })}
      </dl>
    </details>
  )
}
