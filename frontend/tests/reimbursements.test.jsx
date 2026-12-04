import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import ReimbursementsTab from '../src/components/month/ReimbursementsTab'
import TransactionSheet from '../src/components/month/TransactionSheet'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: { currency: 'EUR' } }) }))

it('saves the purchase split and classification together', () => {
  const save = vi.fn()
  render(<TransactionSheet tx={{ id: 8, date: '2026-11-03', description: 'Courses', amount: 40,
    purchase: true, eligible: true, expense_type: null, payer_name: 'Alex', user1_name: 'Alex', month_share: 50 }}
    categories={[]} onSave={save} onClose={vi.fn()} t={i18n.t.bind(i18n)} />)
  fireEvent.change(screen.getByLabelText('Type de dépense'), { target: { value: 'shared' } })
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
