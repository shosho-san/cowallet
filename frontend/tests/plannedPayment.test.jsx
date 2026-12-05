import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import ChargeForm from '../src/components/ChargeForm'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: { currency: 'EUR' } }) }))

it('creates a recurring plan using an available bank debit', async () => {
  const tx = { id: 8, description: 'Example internet', amount: 25, date: '2026-04-03',
    category: 'Services', can_link_expense: true }
  vi.spyOn(api, 'getCategories').mockResolvedValue([{ id: 1, name: 'Services', color: '#000000' }])
  vi.spyOn(api, 'getPaymentMethods').mockResolvedValue([])
  vi.spyOn(api, 'getChargeSuggestions').mockResolvedValue([])
  vi.spyOn(api, 'getMonthTransactions').mockResolvedValue([tx,
    { ...tx, id: 9, linked_expense_id: 3 }, { ...tx, id: 10, can_link_expense: false }])
  const add = vi.spyOn(api, 'addCharge').mockResolvedValue({})
  const saved = vi.fn()
  render(<ChargeForm open monthId={7} config={{}} onClose={vi.fn()} onSaved={saved} />)
  fireEvent.click(screen.getByText(i18n.t('chargeform.field_recurring')))
  await screen.findByRole('option', { name: /Example internet/ })
  const select = screen.getByLabelText(i18n.t('chargeform.payment_label'))
  expect([...select.options].map(opt => opt.value)).toEqual(['', '8'])
  fireEvent.change(select, { target: { value: '8' } })
  fireEvent.click(screen.getByRole('button', { name: i18n.t('chargeform.btn_add'), exact: true }))
  await waitFor(() => expect(saved).toHaveBeenCalled())
  expect(add).toHaveBeenCalledWith(7, expect.objectContaining({ linked_transaction_id: 8,
    is_recurring: true, label: 'Example internet', category: 'Services', amount: 25 }))
})
