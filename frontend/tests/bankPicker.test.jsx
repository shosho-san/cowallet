import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterAll, beforeAll, expect, it, vi } from 'vitest'
import { api } from '../src/api'
import BankPickerModal from '../src/components/settings/BankPickerModal'
import { useBankSettings } from '../src/components/settings/useBankSettings'

vi.mock('../src/api', () => ({
  api: { getBankStatus: vi.fn(), getAspsps: vi.fn() },
}))

// jsdom ne met pas en œuvre la couche modale native.
const dialog = HTMLDialogElement.prototype
const { showModal, close } = dialog
beforeAll(() => {
  dialog.showModal = function () { this.open = true }
  dialog.close = function () { this.open = false }
})
afterAll(() => {
  if (showModal) dialog.showModal = showModal
  else delete dialog.showModal
  if (close) dialog.close = close
  else delete dialog.close
})

const setError = vi.fn()
function Picker() {
  const bank = useBankSettings({ setError })
  return bank.showBankPicker
    ? <BankPickerModal {...bank} />
    : <button onClick={bank.openBankPicker}>Ouvrir</button>
}

it('garde le bon résultat lors de la saisie et des changements rapides de pays', async () => {
  api.getBankStatus.mockResolvedValue({ connections: [{ country: 'FR', provider_name: 'LCL' }] })
  let finishBelgium
  api.getAspsps.mockImplementation(country => {
    if (country === 'BE') return new Promise(resolve => { finishBelgium = resolve })
    if (country === 'ES') return Promise.resolve([{ name: 'Banco España' }])
    return Promise.resolve([{ name: 'PayPal' }, { name: 'CA', full_name: 'Crédit Agricole' }, { name: 'LCL' }])
  })
  render(<Picker />)
  fireEvent.click(screen.getByText('Ouvrir'))
  await screen.findByText('PayPal')
  const search = screen.getByRole('textbox')
  expect(screen.queryByText('LCL')).toBeNull()
  fireEvent.change(search, { target: { value: 'PayP' } })
  expect(screen.getByRole('button', { name: /PayPal/ })).toBeVisible()
  expect(screen.queryByText('CA')).toBeNull()
  fireEvent.change(search, { target: { value: ' crédit-agri ' } })
  expect(screen.getByText('CA')).toBeVisible()
  expect(screen.queryByText('PayPal')).toBeNull()
  fireEvent.change(search, { target: { value: 'inconnue' } })
  expect(screen.queryByText('CA')).toBeNull()

  fireEvent.click(screen.getByRole('button', { name: 'BE' }))
  fireEvent.click(screen.getByRole('button', { name: 'ES' }))
  await screen.findByText('Banco España')
  await act(async () => finishBelgium([{ name: 'Banque belge' }]))
  expect(screen.getByText('Banco España')).toBeVisible()
  expect(screen.queryByText('Banque belge')).toBeNull()
})

it('affiche le logo du fournisseur et remplace une image indisponible', async () => {
  const logo = 'https://enablebanking.com/brands/FR/AXA%20Banque/'
  api.getBankStatus.mockResolvedValue({ connections: [] })
  api.getAspsps.mockResolvedValue([{ name: 'AXA Banque', logo }])
  render(<Picker />)
  fireEvent.click(screen.getByText('Ouvrir'))
  const bank = await screen.findByRole('button', { name: 'AXA Banque' })
  const image = bank.querySelector('img')
  expect(image).toHaveAttribute('src', logo)
  fireEvent.error(image)
  expect(bank.querySelector('img')).toBeNull()
  expect(bank).toHaveTextContent('AB')
})
