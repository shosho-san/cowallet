import { render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { getTestPartner } from '../src/session'

const partner = { id: 2, login: 'marcy', name: 'Marcy' }
vi.mock('../src/context/AuthContext', () => ({
  useAuth: () => ({ user: { displayName: 'Marcy', username: 'marcy' } }),
}))

afterEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('only offers the other member of the current household', () => {
  const config = { account_testing: true, user1_id: 1, user1_login: 'sho', user1_username: 'Shosho',
    user2_id: 2, user2_login: 'marcy', user2_username: 'Marcy' }
  expect(getTestPartner({ userId: 1 }, config)).toEqual(partner)
  expect(getTestPartner({ userId: 2 }, config).login).toBe('sho')
  expect(getTestPartner({ userId: 1 }, { ...config, account_testing: false })).toBeNull()
  expect(getTestPartner({ userId: 3 }, config)).toBeNull()
  expect(getTestPartner({ userId: 1 }, { ...config, user2_id: null })).toBeNull()
})

it('keeps the test banner and identity in the tab until returning', async () => {
  const origin = { userId: 1, token: 'original' }
  localStorage.setItem('user', JSON.stringify(origin))
  localStorage.setItem('token', origin.token)
  const target = { userId: 2, actorId: 1, username: 'marcy' }
  sessionStorage.setItem('cowallet_test_user', JSON.stringify(target))
  vi.resetModules()
  const session = await import('../src/session')
  const { default: TestAccountBanner } = await import('../src/components/TestAccountBanner')
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  render(<TestAccountBanner />)
  expect(screen.getByRole('alert')).toHaveTextContent('Mode test · Marcy (marcy)')
  expect(screen.getByRole('button', { name: 'Revenir à mon compte' })).toBeVisible()
  expect(session.readUser()).toEqual(target)
  expect(session.authHeaders()).toEqual({ Authorization: 'Bearer original', 'X-Cowallet-Test-Account': '2' })
  session.saveUser({ ...target, displayName: 'Marcy' })
  expect(session.readUser().displayName).toBe('Marcy')
  session.clearTestSession()
  expect(session.getToken()).toBeFalsy()
  vi.resetModules()
  const restored = await import('../src/session')
  expect(restored.readUser()).toEqual(origin)
  expect(restored.getToken()).toBe('original')
})
