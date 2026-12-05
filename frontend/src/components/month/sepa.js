// Display-only decoding of French statement labels. Raw data stays available in the sheet.
const debitPrefix = /^(?:(?:PRELVT|PRELEVEMENT|PRÉLÈVEMENT|PRLV)\s+SEPA\b\s*(?:RE[CÇ]U\s+D\/O\s+CONFR[EÈ]RE\b\s*)?)+/i
const markers = /(?:^|[\s./;])(?:(ICS|RUM)\s*[.:=]\s*|(SDR)(?=\d))/gi
const creditorId = /^[A-Z]{2}\d{2}[A-Z0-9]{4,31}$/i
// Public creditor identifier published on the DGFiP SEPA mandate (form 4805-AP-SD).
const dgfipId = 'FR46ZZZ005002'

function decode(text) {
  const match = text.match(debitPrefix)
  const rest = match ? text.slice(match[0].length).trim() : text
  const fields = [...rest.matchAll(markers)]
  const result = { name: match ? rest.slice(0, fields[0]?.index ?? rest.length).trim() : '' }
  for (const [i, field] of fields.entries()) {
    const value = rest.slice(field.index + field[0].length, fields[i + 1]?.index ?? rest.length).trim()
    const key = (field[1] || field[2]).toUpperCase()
    if (key === 'ICS' && creditorId.test(value)) result.ics = value.toUpperCase()
    if (key === 'RUM' && value.length <= 35 && /^[A-Z0-9 /?:().,'+\-]+$/i.test(value)) result.rum = value
    if (key === 'SDR' && /^\d+$/.test(value)) result.sdr = 'SDR' + value
  }
  return result
}

export function sepaDebit(tx) {
  if (tx.is_card || tx.transfer || tx.amount < 0 || tx.is_debit === false || tx.bank_details?.credit_debit_indicator === 'CRDT') return null
  const details = tx.bank_details || {}
  const clean = value => typeof value === 'string' ? value.trim().replace(/\s+/g, ' ') : ''
  const description = clean(tx.description)
  const remittance = clean(details.remittance_information)
  if (!debitPrefix.test(description) && !debitPrefix.test(remittance)) return null

  const records = [...new Set([description, remittance, clean(tx.detail)].filter(Boolean))].map(decode)
  const field = key => records.find(record => record[key])?.[key]
  const ics = field('ics')
  const structured = clean(details['creditor.name'])
  const name = ics === dgfipId ? 'DGFiP – Finances publiques' : structured || field('name')
  return { name, ics, rum: field('rum'), sdr: field('sdr') }
}

// A repeated debit on the same mandate needs no badge. Extend ambiguous suffixes on demand.
export function mandateHints(transactions) {
  const groups = new Map()
  for (const tx of transactions) {
    const sepa = sepaDebit(tx)
    if (!sepa?.ics || !sepa.rum) continue
    if (!groups.has(sepa.ics)) groups.set(sepa.ics, new Map())
    const mandates = groups.get(sepa.ics)
    if (!mandates.has(sepa.rum)) mandates.set(sepa.rum, [])
    mandates.get(sepa.rum).push(tx.id)
  }
  const hints = new Map()
  for (const mandates of groups.values()) {
    if (mandates.size < 2) continue
    const refs = [...mandates.keys()]
    for (const rum of refs) {
      let size = 4
      while (size < rum.length && refs.some(other => other !== rum && other.endsWith(rum.slice(-size)))) size++
      const hint = size >= rum.length ? rum : '…' + rum.slice(-size)
      for (const id of mandates.get(rum)) hints.set(id, hint)
    }
  }
  return hints
}
