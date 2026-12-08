import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import SpendingOverview from '../src/components/month/SpendingOverview'
import i18n from '../src/i18n/i18n'

vi.mock('../src/hooks/useFmt', () => ({ useFmt: () => value => value.toFixed(2) + ' €' }))
it('opens on the signed-in member, and scopes totals, recent rows and zero-impact details together', () => {
  const row = (id, description, payer_id, spending_reason, spending_cents, extra = {}) => ({
    id, description, payer_id, spending_reason, spending_cents, date: '2026-10-03', amount: spending_cents / 100, ...extra,
  })
  const data = { members: { 1: 'Camille', 2: 'Lou' }, rows: [
    row(1, 'Shop', 1, 'expense', 10000), row(2, 'Remboursement A', 2, 'credit', -1500),
    row(3, 'Mon don', 2, 'donation', 4000), row(4, 'Mon salaire', 2, 'income', 0),
    row(5, 'Loyer commun', null, 'expense', 70000, { is_joint_account: true }),
    row(6, 'Inconnu', null, 'expense', 1300),
  ] }
  render(<MemoryRouter><SpendingOverview month={{ id: 8, label: 'Octobre 2026' }} data={data} userId={2}
    forecast={{ members: [{ id: 2, name: 'Lou', planned: 200000, received: 50000 }] }} /></MemoryRouter>)
  const choose = scope => fireEvent.change(screen.getByRole('combobox'), { target: { value: scope } })
  expect(screen.getByRole('combobox')).toHaveValue('2')
  expect(screen.getByText(/Reste à verser : 1500.00 €/)).toBeInTheDocument()
  expect(screen.getByText('25.00 €')).toBeInTheDocument()
  expect(screen.getByText('Mon don')).toBeInTheDocument()
  expect(screen.queryByText('Loyer commun')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: i18n.t('net.view', { count: 3 }) }))
  expect(screen.getByText(i18n.t('net.taxReceipt'))).toBeInTheDocument()
  fireEvent.click(screen.getByRole('checkbox'))
  expect(screen.queryByText('Mon don')).toBeNull()
  expect(screen.getByText('Mon salaire')).toBeInTheDocument()
  choose('1')
  expect(screen.getByText('Shop')).toBeInTheDocument()
  expect(screen.queryByText('Mon salaire')).toBeNull()
  choose('joint')
  expect(screen.getByText('Loyer commun')).toBeInTheDocument()
  choose('all')
  expect(screen.getByText('838.00 €')).toBeInTheDocument()
})
