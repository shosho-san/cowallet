import { expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { api } from '../src/api'
import BankImportPage from '../src/pages/BankImportPage'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: null }) }))
vi.mock('../src/api', () => ({
  api: {
    getMonth: vi.fn(),
    getBankStatus: vi.fn().mockResolvedValue({ connections: [{ id: 1 }] }),
    getMonthTransactions: vi.fn(),
    getBankTransactions: vi.fn(),
    importTransactions: vi.fn(),
  },
}))

it('compte et importe uniquement les opérations cochées visibles après filtrage', async () => {
  api.getMonth.mockResolvedValue({ year: 2026, month: 12 })
  api.getMonthTransactions.mockResolvedValue([])
  api.getBankTransactions.mockResolvedValue([
    { id: 'd', description: 'Librairie', amount: 12, is_debit: true },
    { id: 'c', description: 'Remboursement', amount: 8, is_debit: false },
  ])
  api.importTransactions.mockResolvedValue({ imported: 1 })

  render(
    <MemoryRouter initialEntries={['/bank/import/1']}>
      <Routes>
        <Route path="/bank/import/:monthId" element={<BankImportPage />} />
        <Route path="/months/:id" element={null} />
      </Routes>
    </MemoryRouter>
  )

  fireEvent.click(await screen.findByRole('button', { name: 'Débits uniquement' }))
  fireEvent.click(screen.getByRole('checkbox', { name: /Remboursement/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Toutes les transactions' }))
  expect(screen.queryByRole('button', { name: /^Importer/ })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Tout sélectionner' }))
  expect(screen.getByRole('checkbox', { name: /Librairie/ })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Importer 1 transaction' }))

  await waitFor(() => expect(api.importTransactions).toHaveBeenCalledWith({
    month_id: 1,
    connection_id: 1,
    transactions: [expect.objectContaining({ saltedge_id: 'd' })],
  }))
})

it('demande la banque à importer avant de lire les opérations', async () => {
  api.getBankTransactions.mockClear().mockResolvedValue([])
  api.getBankStatus.mockResolvedValue({ connections: [
    { id: 2, provider_name: 'LCL' }, { id: 7, provider_name: 'PayPal' },
  ] })
  api.getMonth.mockResolvedValue({ year: 2026, month: 12 })
  api.getMonthTransactions.mockResolvedValue([])
  render(<MemoryRouter initialEntries={['/bank/import/1']}>
    <Routes><Route path="/bank/import/:monthId" element={<BankImportPage />} /></Routes>
  </MemoryRouter>)
  const paypal = await screen.findByRole('button', { name: 'PayPal' })
  expect(api.getBankTransactions).not.toHaveBeenCalled()
  fireEvent.click(paypal)
  await waitFor(() => expect(api.getBankTransactions).toHaveBeenCalledWith('2026-12-01', '2026-12-31', 7))
})
