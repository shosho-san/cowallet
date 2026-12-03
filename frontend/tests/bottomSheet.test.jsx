import { act, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import BottomSheet from '../src/components/BottomSheet'

afterEach(() => vi.unstubAllGlobals())

it('cadre la fiche sur la zone visible et suit le clavier pendant la saisie', () => {
  const viewport = Object.assign(new EventTarget(), { height: 740, offsetTop: 0 })
  vi.stubGlobal('visualViewport', viewport)
  const { container, unmount } = render(
    <div style={{ transform: 'translateY(10px)' }}>
      <BottomSheet open onClose={() => {}}>
        <button>Dernière action</button>
      </BottomSheet>
    </div>
  )
  const action = screen.getByRole('button', { name: 'Dernière action' })
  expect(container).not.toContainElement(action)
  const frame = action.closest('.fixed')
  expect(frame.parentElement).toBe(document.body)
  expect(frame).toHaveStyle({ height: '740px', top: '0px' })

  act(() => {
    viewport.height = 380
    viewport.offsetTop = 90
    viewport.dispatchEvent(new Event('resize'))
  })
  expect(frame).toHaveStyle({ height: '380px', top: '90px' })
  act(() => {
    viewport.offsetTop = 45
    viewport.dispatchEvent(new Event('scroll'))
  })
  expect(frame).toHaveStyle({ top: '45px' })
  unmount()
  expect(document.body.style.overflow).not.toBe('hidden')
})
