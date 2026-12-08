import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import App from '../src/App'
import MonthHeader from '../src/components/month/MonthHeader'
import { api } from '../src/api'

vi.mock('../src/api', () => ({ api: { getMonths: vi.fn(), createMonth: vi.fn() } }))
vi.mock('../src/context/AuthContext', () => ({
  useAuth: () => ({ ready: true, user: { username: 'Alice' }, config: { has_group: true } }),
}))
vi.mock('../src/components/Layout', () => ({ default: ({ children }) => children }))
vi.mock('../src/pages/MonthDetailPage', () => ({ default: () => <p>Month detail</p> }))

function Location() {
  const { pathname, search } = useLocation()
  return <output>{pathname + search}</output>
}
function open(path, content = <App />) {
  render(<MemoryRouter initialEntries={[path]}>{content}<Location /></MemoryRouter>)
}

beforeEach(() => vi.resetAllMocks())

it('opens an old months bookmark directly on the current overview', async () => {
  const now = new Date()
  api.getMonths.mockResolvedValue([{ id: 8, year: now.getFullYear() + 1, month: 1 },
    { id: 4, year: now.getFullYear(), month: now.getMonth() + 1 }])
  open('/months')
  expect(await screen.findByText('Month detail')).toBeInTheDocument()
  expect(screen.getByText('/months/4?tab=overview')).toBeInTheDocument()
})

it('allows retry and first-month creation from an empty household', async () => {
  api.getMonths.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([])
  api.createMonth.mockResolvedValue({ id: 9 })
  open('/operations')
  fireEvent.click(await screen.findByRole('button', { name: 'Réessayer' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Créer mon premier mois' }))
  fireEvent.submit(screen.getByRole('combobox', { name: 'Mois' }).closest('form'))
  expect(await screen.findByText('Month detail')).toBeInTheDocument()
  expect(screen.getByText('/months/9?tab=transactions')).toBeInTheDocument()
})

it('opens another month from the header and keeps the selected tab', async () => {
  const months = [{ id: 9, label: 'Mars' }, { id: 4, label: 'Février' }]
  open('/months/9?tab=reimbursements', <MonthHeader month={months[0]} months={months} prevMonth={months[1]} />)
  fireEvent.click(screen.getByRole('button', { name: /Choisir un mois/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Février' }))
  expect(screen.getByText('/months/4?tab=reimbursements')).toBeInTheDocument()
})
