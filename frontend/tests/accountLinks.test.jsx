import { fireEvent, render, screen, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import AccountProfiles from '../src/components/settings/AccountProfiles'
import { api } from '../src/api'
import i18n from '../src/i18n/i18n'

const account = (key, nickname, provider) => ({ key, nickname, provider, name: 'EUR', profile: 'auto',
  linkable: true, source_user_id: 1, wallet: provider === 'PayPal' })
const accounts = [account('w', 'Mon PayPal', 'PayPal'), account('p', 'Personnel', 'LCL'),
  account('j', 'Commun', 'LCL')]
function show(links = []) {
  vi.spyOn(api, 'getAccountProfiles').mockResolvedValue({ accounts, members: [{ id: 1, name: 'Camille' }], links })
  render(<AccountProfiles />)
}
const select = (element, value) => fireEvent.change(element, { target: { value } })
const button = key => screen.getByRole('button', { name: i18n.t(key) })

it('previews the funding account, then replaces the form with the saved rule', async () => {
  const save = vi.spyOn(api, 'linkAccounts').mockResolvedValue({ first: 'p', second: 'w' })
  const remove = vi.spyOn(api, 'unlinkAccounts').mockResolvedValue({ ok: true })
  show()
  expect(await screen.findByLabelText('Portefeuille PayPal')).toHaveValue('w')
  const target = screen.getByLabelText('Compte bancaire débité')
  expect(within(target).queryByRole('option', { name: 'Mon PayPal' })).toBeNull()
  select(target, 'p')
  expect(screen.getByText(/Quand tu paies avec Mon PayPal.*Personnel/)).toBeInTheDocument()
  fireEvent.click(button('settings.save_rule'))
  expect(await screen.findByText('Mon PayPal prélève sur Personnel')).toBeInTheDocument()
  expect(screen.queryByLabelText('Compte bancaire débité')).toBeNull()
  expect(save).toHaveBeenCalledWith('w', 'p')
  fireEvent.click(button('settings.unlink_accounts'))
  expect(await screen.findByRole('button', { name: i18n.t('settings.add_paypal_rule') })).toBeInTheDocument()
  expect(remove).toHaveBeenCalledWith('p', 'w')
})

it('edits an existing rule even when the bank key sorts before the wallet', async () => {
  const previous = { first: 'p', second: 'w' }
  const save = vi.spyOn(api, 'linkAccounts').mockResolvedValue({ first: 'j', second: 'w' })
  const remove = vi.spyOn(api, 'unlinkAccounts').mockResolvedValue({ ok: true })
  show([previous])
  await screen.findByText('Mon PayPal prélève sur Personnel')
  fireEvent.click(button('month_detail.edit'))
  expect(screen.getByLabelText('Compte bancaire débité')).toHaveValue('p')
  select(screen.getByLabelText('Compte bancaire débité'), 'j')
  fireEvent.click(button('settings.save_rule'))
  expect(await screen.findByText('Mon PayPal prélève sur Commun')).toBeInTheDocument()
  expect(save).toHaveBeenCalledWith('w', 'j')
  expect(remove).toHaveBeenCalledWith('p', 'w')
  expect(screen.queryByText('Mon PayPal prélève sur Personnel')).toBeNull()
})

it('offers a separate transfer form with bank accounts on both sides', async () => {
  vi.spyOn(api, 'linkAccounts').mockResolvedValue({ first: 'j', second: 'p' })
  show()
  fireEvent.click(await screen.findByRole('button', { name: i18n.t('settings.add_transfer_rule') }))
  const first = screen.getByLabelText(i18n.t('settings.first_account'))
  expect(within(first).queryByRole('option', { name: 'Mon PayPal' })).toBeNull()
  select(first, 'p')
  select(screen.getByLabelText(i18n.t('settings.second_account')), 'j')
  fireEvent.click(button('settings.save_rule'))
  expect(await screen.findByText('Virements entre Commun et Personnel')).toBeInTheDocument()
})

it('keeps the previous rule on screen if saving the replacement fails', async () => {
  vi.spyOn(api, 'linkAccounts').mockRejectedValue(new Error('offline'))
  const remove = vi.spyOn(api, 'unlinkAccounts').mockClear()
  show([{ first: 'p', second: 'w' }])
  await screen.findByText('Mon PayPal prélève sur Personnel')
  fireEvent.click(button('month_detail.edit'))
  select(screen.getByLabelText('Compte bancaire débité'), 'j')
  fireEvent.click(button('settings.save_rule'))
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(remove).not.toHaveBeenCalled()
  fireEvent.click(button('month_detail.cancel'))
  expect(screen.getByText('Mon PayPal prélève sur Personnel')).toBeInTheDocument()
})
