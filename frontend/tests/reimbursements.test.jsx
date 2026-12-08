import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import ReimbursementsTab from '../src/components/month/ReimbursementsTab'
import TransactionSheet from '../src/components/month/TransactionSheet'
import { balanceLabel } from '../src/utils/repaymentLabel'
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
  const buttons = within(screen.getByRole('group', { name: 'Pour qui ?' })).getAllByRole('button')
  expect(buttons.map(b => b.textContent)).toEqual(['Sam', 'Commun', 'Alex'])
  expect(buttons[2]).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(buttons[0])
  fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
  expect(save).toHaveBeenCalledWith({ expense_type: 'personal', expense_beneficiary_id: 34 })
})

it('describes the same balance from each signed-in member’s perspective', () => {
  const report = { first: 19, second: 34, members: { 19: 'Alex', 34: 'Sam' }, balance: 6200 }
  const fmt = amount => amount + ' €'
  const t = i18n.t.bind(i18n)
  expect(balanceLabel(t, 19, report, fmt)).toBe('Sam te doit 62 €')
  expect(balanceLabel(t, 34, report, fmt)).toBe('Tu dois 62 € à Alex')
  expect(balanceLabel(t, 19, report, fmt, -6200)).toBe('Tu dois 62 € à Sam')
  expect(balanceLabel(t, 34, report, fmt, 0)).toBe(t('repay.balanced'))
})

it('uses the linked expense name on the reimbursement and in the split editor', async () => {
  const raw = 'PRLV ECOLE DU PARC  SCOLARITE DECEMBRE  MANDAT-123'
  const purchase = { id: 21, month_id: 2, label: raw, date: '2026-12-04', payer: 34,
    state: 'due', percent: 33, net: 67100, gross: 67100, remaining: 4041 }
  vi.spyOn(api, 'reimbursements').mockResolvedValue({ members: { 19: 'Alex', 34: 'Sam' },
    first: 19, second: 34, currency: 'EUR', balance: -4041, global_balance: -4041, opening: 0,
    shares: [22143, 44957], advances: [0, 67100], transfers: [], payments: [], refunds: [],
    purchases: [purchase], editable: [purchase] })
  const label = 'Scolarité · École du Parc'
  const month = { id: 2, year: 2026, month: 12, label: 'Décembre',
    charges: [{ label, linked_transaction: { id: 21 } }] }
  render(<MemoryRouter><ReimbursementsTab month={month} /></MemoryRouter>)
  expect(await screen.findByText(label)).toBeVisible()
  expect(screen.queryByText(/MANDAT-123/)).toBeNull()
  fireEvent.click(screen.getAllByRole('button', { name: i18n.t('split.edit') })[0])
  expect(screen.getByRole('option', { name: /Scolarité · École du Parc/ })).toBeInTheDocument()
  vi.restoreAllMocks()
})
