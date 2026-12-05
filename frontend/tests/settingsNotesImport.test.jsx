import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import SettingsPage from '../src/pages/SettingsPage'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

vi.mock('../src/hooks/useIsDesktop', () => ({ useIsDesktop: () => false }))
vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({}) }))
vi.mock('../src/context/PushContext', () => ({ usePush: () => ({}) }))
vi.mock('../src/components/settings/useSettingsForm', () => ({ useSettingsForm: () => ({}) }))
vi.mock('../src/components/settings/useMeSettings', () => ({ useMeSettings: () => ({}) }))
vi.mock('../src/components/settings/useNotifSettings', () => ({ useNotifSettings: () => ({}) }))
vi.mock('../src/components/settings/useBankSettings', () => ({ useBankSettings: () => ({}) }))
vi.mock('../src/components/settings/useSpendingSettings', () => ({
  useSpendingSettings: () => ({ categories: [], paymentMethods: [] }),
}))

it('imports household rules from the settings menu without opening a month', async () => {
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const apply = vi.spyOn(api, 'importRecurringRules').mockResolvedValue(['applied'])
  render(<MemoryRouter initialEntries={['/settings']}>
    <Routes><Route path="/settings/:section?" element={<SettingsPage />} /></Routes>
  </MemoryRouter>)
  const link = screen.getByRole('link', { name: /Importer des notes et intitulés/ })
  expect(link).toHaveAttribute('href', '/settings/imports')
  fireEvent.click(link)
  const data = { rules: [{ match: 'Example Shop', kind: 'merchant', text: 'Local shop' }] }
  const file = new File([JSON.stringify(data)], 'rules.json', { type: 'application/json' })
  Object.defineProperty(file, 'text', { value: async () => JSON.stringify(data) })
  fireEvent.change(screen.getByLabelText(i18n.t('sepa.importFile')), { target: { files: [file] } })
  fireEvent.click(screen.getByRole('button', { name: i18n.t('sepa.apply') }))
  expect(await screen.findByText('Example Shop · ' + i18n.t('sepa.import_applied'))).toBeInTheDocument()
  expect(apply).toHaveBeenCalledWith(data)
})
