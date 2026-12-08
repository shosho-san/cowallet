import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import MonthOverview from '../src/components/month/MonthOverview'
import '../src/i18n/i18n'

vi.mock('../src/api', () => ({ api: {
  reimbursements: async () => ({
    balance: 0, global_balance: 0, first: 1, second: 2, members: { 1: 'Shosho', 2: 'Marcy' },
    outstanding: [{ id: 12, month_id: 7, label: 'Train', date: '2026-10-30', owner: 'Marcy', remaining: 5500 }],
    outstanding_shared: [],
  }),
  getMonthSpending: async () => ({ members: { 1: 'Shosho' }, rows: [] }),
} }))
vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ user: { userId: 1 }, config: null }) }))

it('ouvre la fiche du mois d’origine et affiche uniquement le reste à recevoir', async () => {
  render(<MemoryRouter><MonthOverview month={{ id: 8, label: 'Novembre' }} /></MemoryRouter>)
  const link = await screen.findByRole('link', { name: /Train/ })
  expect(link).toHaveAttribute('href', '/months/7?tab=transactions&transaction=12')
  expect(link).toHaveTextContent('Marcy')
  expect(within(link).getByText('55,00 €')).toBeInTheDocument()
})
