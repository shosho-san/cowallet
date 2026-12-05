import { useState } from 'react'
import { api } from '../../api'

export default function RecurringImport({ onApplied, t }) {
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const [results, setResults] = useState([])
  async function apply() {
    setError(false)
    setBusy(true)
    try {
      if (file.size > 100000) throw Error()
      const data = JSON.parse(await file.text())
      const statuses = await api.importRecurringRules(data)
      setResults(statuses.map((status, index) => ({ status, match: data.rules[index].match, ending: data.rules[index].ending })))
      await onApplied()
    } catch { setError(true) }
    finally { setBusy(false) }
  }
  return <details className="cw-disclosure compact">
    <summary>{t('sepa.importTitle')}</summary>
    <p className="my-2 text-sm">{t('sepa.importHelp')}</p>
    <input type="file" accept=".json,application/json" aria-label={t('sepa.importTitle')} disabled={busy}
      onChange={event => { setFile(event.target.files[0]); setResults([]); setError(false) }}
      className="block w-full text-sm" />
    {file && <button type="button" className="cw-primary my-2" disabled={busy} onClick={apply}>{t('sepa.apply')}</button>}
    {error && <p role="alert">{t('sepa.importError')}</p>}
    {results.length > 0 && <ul aria-live="polite" className="text-sm space-y-1">
      {results.map(({ match, ending, status }, i) => <li key={i}>{match}{ending && ' …' + ending} · {t('sepa.import_' + status)}</li>)}
    </ul>}
  </details>
}
