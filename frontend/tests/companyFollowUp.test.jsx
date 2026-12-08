import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import ReimbursementCase from '../src/components/month/ReimbursementCase'
import { api } from '../src/api'
import '../src/i18n/i18n'

vi.mock('../src/api', () => ({ api: { reimbursementCase: vi.fn(), recordCaseFollowUp: vi.fn() } }))
vi.mock('../src/hooks/useFmt', () => ({ useFmt: () => value => value.toFixed(2) + ' €' }))

it('consigne une relance et affiche immédiatement le nouvel historique et la prochaine date', async () => {
  const initial = { id: 12, month_id: 7, label: 'Billet de train', date: '2026-10-30',
    company: 'Entreprise test', received: 2000, gross: 7500, remaining: 5500, history: [], version: 1 }
  api.reimbursementCase.mockResolvedValue(initial)
  api.recordCaseFollowUp.mockResolvedValue({ ...initial, version: 2, next_follow_up: '2026-12-15',
    history: [{ id: 'key', date: '2026-11-02', method: 'email', actor: 'Marcy', note: 'Justificatif transmis' }] })
  render(<MemoryRouter><ReimbursementCase caseId="12" monthId={8} /></MemoryRouter>)
  expect(await screen.findByText('55.00 €')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Consigner une relance' }))
  fireEvent.change(screen.getByLabelText('Date de la relance'), { target: { value: '2026-11-02' } })
  fireEvent.change(screen.getByLabelText('Action effectuée ou réponse obtenue'), { target: { value: 'Justificatif transmis' } })
  fireEvent.change(screen.getByLabelText('Prochaine relance'), { target: { value: '2026-12-15' } })
  fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
  expect(await screen.findByText('Justificatif transmis')).toBeInTheDocument()
  expect(api.recordCaseFollowUp).toHaveBeenCalledWith('12', expect.objectContaining({
    method: 'email', version: 1, date_done: '2026-11-02', next_follow_up: '2026-12-15',
  }))
  expect(screen.getByText('Marcy')).toBeInTheDocument()
})
