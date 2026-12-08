import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import SplitEditor from '../src/components/month/SplitEditor'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

it('previews the selected booking and saves its displayed split and balance only on confirmation', async () => {
  const report = { first: 7, second: 9, members: { 7: 'Alex', 9: 'Lou' }, editable: [
    { id: 21, label: 'Courses', payer: 9, gross: 30000, percent: 50, date: '2026-10-04' },
  ] }
  const preview = vi.spyOn(api, 'previewSplit').mockResolvedValue({ claim: 9900, balance: -3900 })
  const save = vi.spyOn(api, 'saveSplit').mockResolvedValue({ updated: 21 })
  const done = vi.fn()
  render(<SplitEditor report={report} initialId={21} money={n => (n / 100).toFixed(2) + ' €'}
    purchaseLabel={row => row.label} direction={n => 'Solde ' + n} onSaved={done} onClose={() => {}} />)
  fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '33' } })
  expect(await screen.findByText(/Solde -3900/)).toBeInTheDocument()
  expect(screen.getByText('Lou · 67 % · 201.00 €')).toBeInTheDocument()
  expect(preview).toHaveBeenCalledWith(21, 33)
  expect(save).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: i18n.t('split.save') }))
  await waitFor(() => expect(done).toHaveBeenCalled())
  expect(save).toHaveBeenCalledWith(21, 33, -3900)
})
