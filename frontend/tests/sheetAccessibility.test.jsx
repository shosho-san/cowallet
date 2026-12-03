import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import BottomSheet from '../src/components/BottomSheet'

it('does not expose a closed sheet and names the close action', () => {
  const close = vi.fn()
  const { rerender } = render(<BottomSheet open={false} title="Test" onClose={close}><button>Action</button></BottomSheet>)
  expect(screen.queryByRole('button', { name: 'Action' })).not.toBeInTheDocument()
  rerender(<BottomSheet open title="Test" onClose={close}><button>Action</button></BottomSheet>)
  expect(screen.getByRole('button', { name: 'Fermer' })).toBeInTheDocument()
})
