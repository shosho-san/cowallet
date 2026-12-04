import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import ReimbursementsTab from '../src/components/month/ReimbursementsTab'
import TransactionSheet from '../src/components/month/TransactionSheet'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: { currency: 'EUR', user1_id: 19, user1_username: 'Alex', user2_id: 34, user2_username: 'Sam' } }) }))

it('saves the purchase split and classification together', () => {
  const save = vi.fn()
  render(<TransactionSheet tx={{ id: 8, date: '2026-11-03', description: 'Courses', amount: 40,
    purchase: true, eligible: true, expense_type: null, payer_name: 'Alex', user1_name: 'Alex', month_share: 50 }}
    categories={[]} onSave={save} onClose={vi.fn()} t={i18n.t.bind(i18n)} />)
  fireEvent.click(screen.getByRole('button', { name: 'Commun', exact: true }))
  fireEvent.change(screen.getByLabelText('Part de Alex (%)'), { target: { value: '0' } })
  fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
  expect(save).toHaveBeenCalledWith({ expense_type: 'shared', expense_share: 0 })
})

it('records a partial payment between the actual group members in cents', async () => {
  vi.spyOn(api, 'reimbursements').mockResolvedValue({ members: { 19: 'Alex', 34: 'Sam' },
    first: 19, second: 34, currency: 'EUR', balance: 15000, global_balance: 15000, opening: 0,
    shares: [25000, 25000], advances: [40000, 10000], transfers: [], payments: [], purchases: [], refunds: [] })
  const record = vi.spyOn(api, 'recordRepayment').mockResolvedValue({ id: 4 })
  render(<MemoryRouter><ReimbursementsTab month={{ id: 2, year: 2026, month: 11, label: 'Novembre' }} /></MemoryRouter>)
  fireEvent.click(await screen.findByRole('button', { name: 'Enregistrer un remboursement' }))
  fireEvent.change(screen.getByLabelText(/Montant versé/), { target: { value: '100,01' } })
  fireEvent.click(screen.getByRole('button', { name: 'Enregistrer', exact: true }))
  await waitFor(() => expect(record).toHaveBeenCalledWith(expect.objectContaining({ debtor: 34, currency: 'EUR', cents: 10001 })))
  vi.restoreAllMocks()
})

it('shows the merchant, account tags and repayment status on the purchase link', async () => {
  vi.spyOn(api, 'reimbursements').mockResolvedValue({ members: { 19: 'Alex', 34: 'Sam' },
    first: 19, second: 34, balance: 6200, global_balance: 6200, opening: 0, shares: [6200, 6200],
    advances: [12400, 0], transfers: [], payments: [], refunds: [], purchases: [
      { id: 8, month_id: 2, label: 'CARTE 123456 CB LIBRAIRIE 30/11/26 CBLM NOM COMPLET',
        category: 'Shopping', bank_display_name: 'Compte courses', payer: 19, state: 'due',
        date: '2026-12-01', percent: 50, net: 12400, remaining: 6200 },
    ] })
  render(<MemoryRouter><ReimbursementsTab month={{ id: 2, year: 2026, month: 12, label: 'Décembre' }} /></MemoryRouter>)
  const link = await screen.findByRole('link', { name: /LIBRAIRIE/ })
  expect(link).toHaveAttribute('href', '/months/2?tab=transactions&transaction=8')
  for (const tag of ['Shopping', 'Compte courses', 'Alex', 'Commun', 'À rembourser']) {
    expect(within(link).getByText(tag)).toBeVisible()
  }
  expect(link).not.toHaveTextContent('CBLM')
  vi.restoreAllMocks()
})

it('assigns a personal purchase to the selected member while preserving its payer', () => {
  const save = vi.fn()
  render(<TransactionSheet tx={{ id: 8, date: '2026-12-01', description: 'Courses', amount: 15.20,
    purchase: true, eligible: true, payer_name: 'Alex', payer_id: 19, month_share: 50 }}
    categories={[]} onSave={save} onClose={vi.fn()} t={i18n.t.bind(i18n)} />)
  const buttons = within(screen.getByRole('group', { name: 'Type de dépense' })).getAllByRole('button')
  expect(buttons.map(b => b.textContent)).toEqual(['Alex', 'Commun', 'Sam'])
  expect(buttons[0]).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(buttons[2])
  fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
  expect(save).toHaveBeenCalledWith({ expense_type: 'personal', expense_beneficiary_id: 34 })
})
