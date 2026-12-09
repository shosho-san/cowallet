import { describe, it, expect } from 'vitest'
import i18n from '../src/i18n/i18n'
import { transactionListLabel, txLabel, txKind, txKindLabel, txDay } from '../src/components/month/transactions'

const t = i18n.t.bind(i18n)

describe('libellés des transactions', () => {
  it('txLabel retire « PRLV SEPA » en tête et resserre les espaces', () => {
    expect(txLabel('PRLV SEPA Assurance Exemple  Contrat')).toBe('Assurance Exemple Contrat')
    expect(txLabel('prlv sepa Assurance Exemple')).toBe('Assurance Exemple')
    expect(txLabel('CB  Boulangerie du coin')).toBe('CB Boulangerie du coin')
    expect(txLabel('VIR PRLV SEPA Alex')).toBe('VIR PRLV SEPA Alex')
  })

  it('txKind : carte, prélèvement ou rien', () => {
    expect(txKind({ is_card: true, description: 'PRLV SEPA X' })).toBe('card')
    expect(txKind({ is_card: false, description: 'PRLV SEPA Assurance Exemple' })).toBe('debit')
    expect(txKind({ is_card: false, description: 'VIR Alex' })).toBe(null)
  })

  it('txKindLabel nomme le porteur de la carte quand il est connu', () => {
    expect(txKindLabel({ is_card: true, card_owner: 'Sam', description: 'Boulangerie du coin' }, t)).toBe('Carte de Sam')
    expect(txKindLabel({ is_card: true, description: 'Boulangerie du coin' }, t)).toBe('Carte')
    expect(txKindLabel({ is_card: false, card_owner: 'Sam', description: 'PRLV SEPA Assurance Exemple' }, t)).toBe('Prélèvement')
    expect(txKindLabel({ is_card: false, description: 'VIR Alex' }, t)).toBe(null)
  })

  it("txDay préfère la date d'achat à celle d'enregistrement", () => {
    expect(txDay({ date: '2026-09-17', purchase_date: '2026-09-15' })).toBe('2026-09-15')
    expect(txDay({ date: '2026-09-17', purchase_date: null })).toBe('2026-09-17')
  })
})

it('compacts statement metadata in the list and keeps the merchant, location and transfer purpose', () => {
  const label = description => transactionListLabel({ description })
  expect(label('CARTE 123456 CB EPICERIE DU 20 26/11/26 CBLM SAM EXEMPLE')).toBe('EPICERIE DU 20')
  expect(label('RETRAIT DAB 123456 CB RETRAIT DU 26/11 PARIS')).toBe('Retrait PARIS')
  expect(label('CB RETRAIT DU 26/11')).toBe('Retrait')
  expect(label('VIREMENT INSTANTANE\nVIR INST M EXEMPLE\nLoyer novembre\nIPR000123')).toBe('M EXEMPLE Loyer novembre')
  expect(label('Achat 2026 édition limitée')).toBe('Achat 2026 édition limitée')
})

it('shows only the creditor for a fixed-width direct debit without a linked expense', () => {
  const description = 'PRLV ECOLE DU PARC  SCOLARITE DECEMBRE  MANDAT-123'
  expect(transactionListLabel({ description })).toBe('ECOLE DU PARC')
  expect(transactionListLabel({ description, merchant_alias: 'École du quartier' })).toBe('École du quartier')
})

it('shows the linked wallet merchant while retaining the bank debit type and explicit labels', () => {
  const tx = { description: 'Uber Payments BV', paypal_merchant: 'Uber', amount: 26.96,
    bank_details: { 'creditor.name': 'PayPal Europe', remittance_information: 'PRLV SEPA PayPal Europe' } }
  expect(transactionListLabel(tx)).toBe('Uber')
  expect(txKind(tx)).toBe('debit')
  expect(transactionListLabel({ ...tx, merchant_alias: 'Chauffeur' })).toBe('Chauffeur')
  expect(transactionListLabel({ ...tx, transaction_label: 'Trajet gare' })).toBe('Trajet gare')
  expect(transactionListLabel({ ...tx, paypal_merchant: null })).toBe('PayPal Europe')
})
