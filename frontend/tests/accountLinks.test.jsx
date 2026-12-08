import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import AccountProfiles from '../src/components/settings/AccountProfiles'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

it('links a wallet to a specific bank account and removes the saved rule', async () => {
  const account = (key, nickname, provider) => ({ key, nickname, provider, name: 'EUR', profile: 'auto',
    linkable: true, source_user_id: 1, wallet: provider === 'PayPal' })
  vi.spyOn(api, 'getAccountProfiles').mockResolvedValue({
    accounts: [account('w', 'Mon PayPal', 'PayPal'), account('p', 'Personnel', 'LCL'),
      account('j', 'Commun', 'LCL')], members: [{ id: 1, name: 'Camille' }], links: [],
  })
  const save = vi.spyOn(api, 'linkAccounts').mockResolvedValue({ first: 'p', second: 'w' })
  const remove = vi.spyOn(api, 'unlinkAccounts').mockResolvedValue({ ok: true })
  render(<AccountProfiles />)
  fireEvent.change(await screen.findByLabelText(i18n.t('settings.first_account')), { target: { value: 'w' } })
  const target = screen.getByLabelText(i18n.t('settings.second_account'))
  expect(within(target).getByRole('option', { name: /Personnel/ })).toHaveValue('p')
  fireEvent.change(target, { target: { value: 'p' } })
  fireEvent.click(screen.getByRole('button', { name: i18n.t('settings.link_accounts') }))
  const unlink = await screen.findByRole('button', { name: i18n.t('settings.unlink_accounts') })
  expect(save).toHaveBeenCalledWith('w', 'p')
  expect(within(target).queryByRole('option', { name: /Personnel/ })).toBeNull()
  fireEvent.click(unlink)
  expect(await within(target).findByRole('option', { name: /Personnel/ })).toHaveValue('p')
  expect(remove).toHaveBeenCalledWith('p', 'w')
})
