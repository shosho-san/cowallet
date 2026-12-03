import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import TransactionSheet from '../src/components/month/TransactionSheet'
import i18n from '../src/i18n/i18n'

vi.mock('../src/context/AuthContext', () => ({ useAuth: () => ({ config: {} }) }))

it('keeps one association button while editing and saving a transaction note', () => {
  const save = vi.fn()
  render(<TransactionSheet tx={{ id: 8, date: '2026-11-23', amount: 4.55, description: 'MONOP VALMY' }}
    categories={[]} onManualLink={vi.fn()} onSave={save} onClose={vi.fn()} t={i18n.t.bind(i18n)} />)
  const note = screen.getByLabelText('Note')
  const lookup = () => screen.getAllByRole('button', { name: 'Associer par montant' })
  expect(lookup()).toHaveLength(1)
  for (const letter of 'Monop Valmy') {
    fireEvent.change(note, { target: { value: note.value + letter } })
    expect(lookup()).toHaveLength(1)
  }
  fireEvent.keyDown(note, { key: 'Enter' })
  expect(save).toHaveBeenCalledWith({ note: 'Monop Valmy' })
})
