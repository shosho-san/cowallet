import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import TransactionSheet from '../src/components/month/TransactionSheet'
import i18n from '../src/i18n/i18n'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: { user1_id: 17, user1_username: "Alex", user2_id: 26, user2_username: "Sam" } }) }))

it('keeps one association button while editing and saving a transaction note', () => {
  const save = vi.fn()
  render(<TransactionSheet tx={{ id: 8, date: '2026-11-23', amount: 4.55, description: 'MONOP VALMY' }}
    categories={[]} onManualLink={vi.fn()} onSave={save} onClose={vi.fn()} t={i18n.t.bind(i18n)} />)
  const note = screen.getByLabelText('Note')
  const lookup = () => screen.getAllByRole('button', { name: 'Associer par montant' })
  expect(lookup()).toHaveLength(1)
  for (const letter of 'Monop Valmy') {
    fireEvent.change(note, { target: { value: note.value + letter } })
    expect(lookup()).toHaveLength(1)
  }
  fireEvent.keyDown(note, { key: 'Enter' })
  expect(save).toHaveBeenCalledWith({ note: 'Monop Valmy' })
})

it('saves the recurring note independently of the payer and the individual note', () => {
  const save = vi.fn()
  const t = i18n.t.bind(i18n)
  render(<TransactionSheet tx={{ id: 9, date: '2026-11-23', amount: 25,
    description: 'PRLV SEPA SAMPLE', has_mandate: true, mandate_note: 'Previous',
    note: 'One payment', expense_type: 'personal', payer_id: 1 }}
    categories={[]} onSave={save} onClose={vi.fn()} t={t} />)
  fireEvent.click(screen.getByText('Note du mandat · Previous'))
  fireEvent.change(screen.getByLabelText(t('sepa.noteScope')), { target: { value: 'New policy' } })
  fireEvent.click(screen.getByRole('button', { name: t('repay.save') }))
  expect(save).toHaveBeenCalledWith({ mandate_note: 'New policy' })
})

it('renames a merchant without editing the bank label or the note', () => {
  const save = vi.fn()
  const t = i18n.t.bind(i18n)
  render(<TransactionSheet tx={{ id: 12, date: '2026-11-23', amount: 25,
    description: 'CB SAMPLE STORE 23/11', can_rename_merchant: true, is_card: true }}
    categories={[]} onSave={save} onClose={vi.fn()} t={t} />)
  fireEvent.click(screen.getByText(t('sepa.editLabel')))
  fireEvent.change(screen.getByLabelText(t('sepa.labelScope')), { target: { value: 'My grocery' } })
  fireEvent.click(screen.getByRole('checkbox', { name: t('sepa.allPurchases') }))
  expect(screen.getByLabelText(t('sepa.aliasScope'))).toHaveValue('My grocery')
  fireEvent.click(screen.getByRole('button', { name: t('repay.save') }))
  expect(save).toHaveBeenCalledWith({ merchant_alias: 'My grocery' })
})

it('assigns a received transfer to one member from the transaction sheet', () => {
  const save = vi.fn()
  const t = i18n.t.bind(i18n)
  render(<TransactionSheet tx={{ id: 13, date: '2026-11-23', amount: -2000, description: 'Incoming',
    category: 'Virements internes', can_assign_contribution: true }}
    categories={[]} onSave={save} onClose={vi.fn()} t={t} />)
  fireEvent.click(screen.getByRole('button', { name: 'Sam' }))
  fireEvent.click(screen.getByRole('button', { name: t('repay.save') }))
  expect(save).toHaveBeenCalledWith({ contribution_user_id: 26 })
})

it('edits the individual label when the bank supplied no recognizable merchant', () => {
  const save = vi.fn()
  const t = i18n.t.bind(i18n)
  render(<TransactionSheet tx={{ id: 21, date: '2026-11-23', amount: 25,
    description: 'RETRAIT DAB', can_rename_merchant: false }}
    categories={[]} onSave={save} onClose={vi.fn()} t={t} />)
  fireEvent.click(screen.getByText('Modifier le libellé'))
  fireEvent.change(screen.getByLabelText('Libellé pour cette opération uniquement'), { target: { value: 'Espèces marché' } })
  fireEvent.click(screen.getByRole('button', { name: t('repay.save') }))
  expect(save).toHaveBeenCalledWith({ transaction_label: 'Espèces marché' })
})
