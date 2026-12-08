import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import PaypalPlan from '../src/components/month/PaypalPlan'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('../src/api', () => ({ api: { linkPaypalPlan: vi.fn() } }))
vi.mock('../src/hooks/useFmt', () => ({ useFmt: () => value => value.toFixed(2) }))

it('asks before linking a loan to the chosen merchant purchase', async () => {
  const update = vi.fn()
  const t = i18n.t.bind(i18n)
  const tx = { id: 2, paypal_plan: { loan: true, choices: [
    { id: 3, label: 'Merchant', amount: 38199, date: '2026-12-08' },
  ] } }
  render(<PaypalPlan tx={tx} t={t} onChanged={update} />)
  expect(api.linkPaypalPlan).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: t('paypalPlan.link') }))
  expect(api.linkPaypalPlan).toHaveBeenCalledWith(2, 3)
  await waitFor(() => expect(update).toHaveBeenCalled())
})

it('links to the booked debit and distinguishes estimated amounts', () => {
  const t = i18n.t.bind(i18n)
  const tx = { id: 3, paypal_plan: { loan: false, purchase: { id: 3 }, remaining: 28649,
    choices: [], parts: [{ slot: 1, id: 8, month_id: 1, bank: 'LCL', bank_date: '2026-12-10', date: '2026-12-08', amount: 9550 }],
    upcoming: [{ slot: 4, date: '2027-03-08', amount: 9549 }] } }
  render(<MemoryRouter><PaypalPlan tx={tx} t={t} /></MemoryRouter>)
  fireEvent.click(screen.getByText(t('paypalPlan.schedule')))
  expect(screen.getByText(/LCL/)).toBeInTheDocument()
  expect(screen.getByRole('link')).toHaveAttribute('href', '/months/1?tab=transactions&transaction=8')
  expect(screen.getByText(/95\.49/)).toBeInTheDocument()
})
