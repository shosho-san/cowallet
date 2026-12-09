import { sepaDebit } from './sepa.js'

// Transactions importées : libellé, nature (carte, prélèvement) et jour, partagés par la liste et la feuille

// Libellé de la banque tel quel (on le retrouve sur le relevé), sans le « PRLV SEPA » déjà dit par « Prélèvement »
export const txLabel = d => d.replace(/^PRLV SEPA\s+/i, '').replace(/\s{2,}/g, ' ')
export const txKind  = tx => tx.is_card ? 'card' : sepaDebit(tx) ? 'debit' : null
// « Carte de Sam » quand la carte est reconnue (Réglages › Compte), sinon « Carte » / « Prélèvement »
export const txKindLabel = (tx, t) => {
  const kind = txKind(tx)
  if (kind === 'card' && tx.card_owner) return t('month_detail.tx_card_of', { name: tx.card_owner })
  return kind ? t(`month_detail.tx_${kind}`) : null
}
// Paiement par carte : la vraie date d'achat, la banque l'enregistre 1 à 3 jours plus tard
export const txDay = tx => tx.purchase_date || tx.date

export function dayLabel(iso, language, unknown) {
  const date = new Date(`${iso}T00:00:00`)
  return Number.isNaN(date.getTime()) ? unknown : date.toLocaleDateString(language, {
    weekday: 'long', day: 'numeric', month: 'long',
  })
}

export function transactionListLabel(tx) {
  if (tx.transaction_label) return tx.transaction_label
  if (tx.merchant_alias) return tx.merchant_alias
  if (tx.paypal_merchant) return tx.paypal_merchant
  const debit = sepaDebit(tx)
  if (debit?.name) return debit.name
  const raw = (tx.description || '').trim()
  // Some banks put the creditor before fixed-width remittance and mandate fields.
  const debitFields = /^PRLV\s+(?!SEPA\b)(.+?)(?:\s{2,}|[\r\n]+)\S/i.exec(raw)
  if (debitFields) return debitFields[1].trim()
  const lines = raw.split(/\r?\n/).map(line => line.trim()).filter(Boolean)
  const flat = lines.join(' ').replace(/\s+/g, ' ')
  const date = /\b\d{2}\/\d{2}(?:\/(?:\d{4}|\d{2}))?\b/g
  if (!/^CB RETRAIT\b/i.test(flat) && /^(?:CARTE\s+\d+\s+CB|CB\s+)/i.test(flat)) {
    const merchant = flat.replace(/^(?:CARTE\s+\d+\s+)?CB\s+/i, '')
      .replace(/^CRV\*\s*/i, '').replace(/\s+CBLM\b.*$/i, '').replace(date, '').trim()
    return merchant || flat
  }
  if (/^(?:RETRAIT DAB|CB RETRAIT)/i.test(flat)) {
    const place = flat.replace(/^(?:RETRAIT DAB\s*(?:\d+\s*)?)?(?:CB\s+RETRAIT\s*(?:DU\s*)?)?/i, '')
      .replace(date, '').trim()
    return ['Retrait', place].filter(Boolean).join(' ')
  }
  if (/^VIR(?:EMENT|\b)/i.test(flat)) {
    if (tx.category === 'Virements internes' && (tx.budget_detail || tx.note?.trim())) {
      return tx.budget_detail || tx.note.trim()
    }
    const meaningful = lines.filter(line => !/^(?:Virement (?:permanent|instantan[ée])|EMET\s*=.*)$/i.test(line))
      .join(' ').replace(/\s+\b(?:SCA|SCR|IPR)(?=[A-Z0-9]{0,20}\d)[A-Z0-9]{3,30}\b/gi, '')
      .replace(/^(?:VIREMENT(?:\s+(?:INSTANTAN[ÉE]|PERMANENT(?: CREDIT)?|SEPA RE[ÇC]U))?\s+)?VIR(?:EMENT)?[.\s]+(?:(?:SEPA|INST|PERMANENT)\s+)?/i, '')
    return meaningful.trim() || flat
  }
  return txLabel(flat)
}
