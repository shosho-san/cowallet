import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import BudgetPage from '../src/pages/BudgetPage'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('recharts', () => ({ Sankey: () => null, Tooltip: () => null, ResponsiveContainer: () => null }))
vi.mock('../src/context/AuthContext', () => ({
  useAuth: () => ({ config: { currency: 'EUR' }, getMyUserKey: () => 'user2' }),
}))

const budget = [{ id: 1, type: 'income', amount: 1500, category: 'Revenus', label: 'Salaire' },
  { id: 2, type: 'expense', amount: 10, category: null, label: 'Revue' }]
const monthly = (id, month, due) => ({ id, year: 2026, month, label: `Mois ${month}`, user2_due: due, user1_due: 90 })
const recent = monthly(3, 10, 30)
const history = [monthly(1, 8, 24), monthly(2, 9, 21), recent, monthly(4, 7, 100)]
const t = i18n.t.bind(i18n)
async function openShare() {
  await screen.findByRole('heading', { name: t('design.myBudget') })
  const header = within(screen.getByRole('banner'))
  fireEvent.click(header.getByRole('button', { name: /Ma part du foyer/ }))
  return header
}

beforeEach(() => {
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  vi.spyOn(api, 'getBudget').mockResolvedValue(budget)
  vi.spyOn(api, 'getMonths').mockResolvedValue(history)
  vi.spyOn(api, 'getMonth').mockResolvedValue({ ...recent, total: 120, user2_share: 25, charges: [
    { id: 7, label: 'Internet', category: 'Services', amount: 125, actual_amount: 120,
      linked_transaction: { id: 98, amount: 120 } },
  ] })
})

it('traces the user’s rounded share to the months, plans and linked payments used', async () => {
  render(<BudgetPage />)
  const header = await openShare()
  expect(header.getByRole('button', { name: /Ma part du foyer/ })).toHaveTextContent('25,00')
  expect(screen.queryByText('Mois 7')).toBeNull()
  expect(await screen.findByRole('link', { name: /Internet.*120,00/ })).toHaveAttribute('href', '/months/3?charge=7')
  expect(screen.getByRole('link', { name: /Voir le paiement/ })).toHaveAttribute('href', '/months/3?tab=transactions&transaction=98')
  expect(api.getMonth).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole('button', { name: t('budget.shared_last') }))
  expect(header.getByRole('button', { name: /Ma part du foyer/ })).toHaveTextContent('30,00')
  expect(screen.queryByText('Mois 9')).toBeNull()
  fireEvent.click(header.getByRole('button', { name: /Dépenses perso/ }))
  expect(screen.getByDisplayValue('Revue')).toBeInTheDocument()
})

it('explains a manual share without attributing bank payments to it', async () => {
  api.getBudget.mockResolvedValue([...budget, { id: 4, type: 'shared', amount: 89 }])
  render(<BudgetPage />)
  const header = await openShare()
  expect(header.getByRole('button', { name: /Ma part du foyer/ })).toHaveTextContent('89,00')
  expect(screen.getByText(t('budget.custom_basis'))).toBeInTheDocument()
  expect(api.getMonth).not.toHaveBeenCalled()
})

it('retries a failed month detail without discarding the estimated share', async () => {
  api.getMonth.mockRejectedValueOnce(new Error('offline'))
  render(<BudgetPage />)
  await openShare()
  expect(await screen.findByRole('alert')).toHaveTextContent(t('budget.detail_error'))
  fireEvent.click(screen.getByRole('button', { name: t('chargeform.payment_retry') }))
  expect(await screen.findByRole('link', { name: /Internet/ })).toBeInTheDocument()
})
