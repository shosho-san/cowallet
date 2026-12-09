import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, useSearchParams } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import MonthOverview from '../src/components/month/MonthOverview'
import PendingReimbursements from '../src/components/month/PendingReimbursements'
import ReimbursementCase from '../src/components/month/ReimbursementCase'
import { useAuth } from '../src/context/AuthContext'
import '../src/i18n/i18n'

vi.mock('../src/api', () => ({ api: {
  reimbursements: async () => ({
    first: 1, second: 2, members: { 1: 'Shosho', 2: 'Marcy' },
    outstanding: [
      { id: 10, month_id: 8, label: 'Taxi', date: '2026-11-02', payer: 1, remaining: 2400 },
      { id: 11, month_id: 8, label: 'Hôtel', date: '2026-11-03', payer: 2, remaining: 1000 },
      { id: 12, month_id: 7, label: 'Train', date: '2026-10-30', payer: 2, remaining: 5500, company: 'Entreprise test', next_follow_up: '2020-01-01' },
      { id: 14, month_id: 8, label: 'Loyer', date: '2026-11-02', joint: true, remaining: 3000 },
    ],
    purchases: [{ id: 13, month_id: 8, label: 'Courses', date: '2026-11-01', payer: 1, remaining: 1800 }],
  }),
  reimbursementCase: async id => ({
    id: Number(id), month_id: 7, label: 'Dossier ' + id, remaining: 5500,
    gross: 7500, company: 'Entreprise test', history: [],
  }),
  getMonthSpending: async () => ({ members: { 1: 'Shosho' }, rows: [] }),
} }))
vi.mock('../src/context/AuthContext', () => ({ useAuth: vi.fn() }))

it('résume le montant personnel et donne accès à la fiche depuis l’accueil', async () => {
  useAuth.mockReturnValue({ user: { userId: 1 }, config: null })
  render(<MemoryRouter><MonthOverview month={{ id: 8, label: 'Novembre' }} /></MemoryRouter>)
  const link = await screen.findByRole('link', { name: /À recevoir par Shosho/ })
  expect(link).toHaveAttribute('href', '/months/8?tab=pending')
  expect(link).toHaveTextContent('24,00 €')
  expect(screen.queryByText('Courses')).toBeNull()
})

it('ouvre le dossier de la ligne choisie depuis la liste personnelle de l’accueil', async () => {
  useAuth.mockReturnValue({ user: { userId: 2 }, config: null })
  function DashboardRoute() {
    const [params] = useSearchParams()
    return params.has('case') ? <ReimbursementCase caseId={params.get('case')} monthId={8} />
      : <MonthOverview month={{ id: 8, label: 'Novembre' }} />
  }
  render(<MemoryRouter initialEntries={['/months/8?tab=overview']}><DashboardRoute /></MemoryRouter>)
  const train = await screen.findByRole('link', { name: /Train/ })
  expect(within(train.closest('ul')).getAllByRole('listitem').map(row => within(row).getByRole('link').getAttribute('href'))).toEqual([
    '/months/8?tab=pending&recipient=2&case=12', '/months/8?tab=pending&recipient=2&case=11',
  ])
  expect(train).toHaveTextContent('Entreprise test')
  expect(train).toHaveTextContent('55,00 €')
  expect(screen.queryByText('Taxi')).toBeNull()
  expect(screen.queryByText('Loyer')).toBeNull()
  fireEvent.click(train)
  expect(await screen.findByRole('heading', { name: 'Dossier 12' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Historique des relances' })).toBeInTheDocument()
})

it.each([[1, 'Taxi', 'Train'], [2, 'Train', 'Taxi']])('ouvre par défaut la fiche de la personne %s', async (id, shown, hidden) => {
  useAuth.mockReturnValue({ user: { userId: id }, config: null })
  render(<MemoryRouter initialEntries={['/months/8?tab=pending']}><PendingReimbursements monthId={8} /></MemoryRouter>)
  const select = await screen.findByRole('combobox', { name: 'Personne à rembourser' })
  expect(select).toHaveValue(String(id))
  expect(screen.queryByText('Courses')).toBeNull()
  expect(screen.queryByText('Entre vous')).toBeNull()
  expect(screen.getByText(shown)).toBeInTheDocument()
  expect(screen.queryByText(hidden)).toBeNull()
  fireEvent.change(select, { target: { value: '2' } })
  expect(screen.getByRole('heading', { name: 'Relances à faire' })).toBeInTheDocument()
  const link = screen.getByRole('link', { name: /Train/ })
  expect(within(link).getByText('55,00 €')).toBeInTheDocument()
  expect(link).toHaveAttribute('href', '/months/8?tab=pending&recipient=2&case=12')
  fireEvent.change(select, { target: { value: 'joint' } })
  expect(screen.getByText('Loyer')).toBeInTheDocument()
  expect(screen.queryByText('Train')).toBeNull()
})
