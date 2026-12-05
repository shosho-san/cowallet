import { describe, it, expect } from 'vitest'
import { mandateHints, sepaDebit } from '../src/components/month/sepa.js'
import { transactionListLabel, txKind } from '../src/components/month/transactions.js'

const prefix = 'PRELVT SEPA RECU D/O CONFRERE'
const label = (name, rum, ics = 'FR12ZZZ123456') =>
  `${prefix}\nPRLV SEPA ${name}\nICS.${ics} .RUM.${rum} SDR123456789`

describe('SEPA statement display', () => {
  it('decodes an existing LCL row from its label and keeps the original intact', () => {
    const raw = label('Fournisseur Exemple', 'MANDAT-0051')
    const tx = { description: raw }
    expect(sepaDebit(tx)).toEqual({ name: 'Fournisseur Exemple', ics: 'FR12ZZZ123456', rum: 'MANDAT-0051', sdr: 'SDR123456789' })
    expect(transactionListLabel(tx)).toBe('Fournisseur Exemple')
    expect(txKind(tx)).toBe('debit')
    expect(tx.description).toBe(raw)
  })
  it('uses the bank creditor and reads separately supplied remittance details', () => {
    const tx = { description: prefix, bank_details: {
      'creditor.name': 'Créancier complet', remittance_information: label('CREANCIER INC', 'AB 007-XL', 'BE39ZZZCITD000000000'),
    } }
    expect(sepaDebit(tx)).toMatchObject({ name: 'Créancier complet', rum: 'AB 007-XL', ics: 'BE39ZZZCITD000000000' })
  })
  it('recognises the public DGFiP identifier and preserves unknown creditor names', () => {
    expect(transactionListLabel({ description: label('DIRECTION GENERALE DE', 'TEST', 'FR46ZZZ005002') })).toBe('DGFiP – Finances publiques')
    expect(transactionListLabel({ description: label('BQ EXEMPLE 105', 'TEST') })).toBe('BQ EXEMPLE 105')
    expect(transactionListLabel({ description: 'Prélèvement SEPA Club de sport' })).toBe('Club de sport')
  })
  it('does not reclassify card payments, transfers, or credits', () => {
    expect(sepaDebit({ description: 'VIR PRLV SEPA Exemple' })).toBeNull()
    expect(sepaDebit({ description: 'CARTE 123456 CB EPICERIE', bank_details: { 'creditor.name': 'Banque' } })).toBeNull()
    expect(sepaDebit({ description: label('Test', 'M1'), is_card: true })).toBeNull()
    expect(sepaDebit({ description: label('Test', 'M1'), amount: -20 })).toBeNull()
  })
  it('distinguishes mandates only within the same creditor, extending colliding suffixes', () => {
    const row = (id, ref, ics) => ({ id, description: label('Assurance', ref, ics) })
    const rows = [row(1, 'ABC10004'),row(2, 'ABC10004'),row(3, 'ABC20004'),row(4, 'ABC30004','FR23ZZZ123456')]
    expect([...mandateHints(rows)]).toEqual([[1,'…10004'],[2,'…10004'],[3,'…20004']])
    expect(mandateHints(rows.slice(0,2)).size).toBe(0)
  })
  it('retains the available label when identification is incomplete', () => {
    expect(transactionListLabel({ description: prefix })).toBe(prefix)
    expect(sepaDebit({ description: 'PRLV SEPA Exemple ICS:inconnu' }).ics).toBeUndefined()
  })
})
