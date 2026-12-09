/* Run against the disposable Lighthouse container using its real API and built application. */
const assert = require('node:assert/strict')
const { chromium, devices } = require('playwright-core')
const { readFileSync, appendFileSync } = require('node:fs')

let stage = 'session'
function checkpoint(name) {
  stage = name
  console.log('Mobile repayment check:', name)
}

async function testPhone() {
  const { token, monthId } = JSON.parse(readFileSync(process.argv[2], 'utf8'))
  checkpoint('launch')
  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const phone = await browser.newContext({ ...devices['Pixel 7'], viewport: { width: 320, height: 640 }, locale: 'fr-FR' })
    const page = await phone.newPage()
    await page.addInitScript(token => {
      localStorage.setItem('token', token)
      localStorage.setItem('user', JSON.stringify({ username: 'mobile-a', userId: 19 }))
      localStorage.setItem('cowallet_lang', 'fr')
    }, token)
    checkpoint('open-transactions')
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=transactions')
    checkpoint('open-filters')
    await page.getByText('Filtres et sélection').click()
    await page.getByRole('button', { name: 'Sélectionner des achats' }).click()
    checkpoint('select-all')
    await page.getByRole('button', { name: 'Sélectionner les achats affichés' }).click()
    checkpoint('mark-shared')
    await page.getByRole('button', { name: 'Marquer comme commun (2)' }).click()
    await page.getByRole('button', { name: 'Sélectionner des achats' }).waitFor()
    checkpoint('filter-type')
    await page.getByLabel('Type de dépense').selectOption('shared')
    checkpoint('filter-payer')
    await page.getByLabel('Payeur', { exact: true }).selectOption('19')
    checkpoint('filter-state')
    await page.getByLabel('État du remboursement').selectOption('partial')
    checkpoint('open-purchase')
    await page.getByRole('button', { name: /Charges mobile/ }).click()
    await page.locator('summary').filter({ hasText: /^Note$/ }).click()
    await page.getByLabel('Note', { exact: true }).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    checkpoint('open-repayments')
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=reimbursements')
    await page.getByText(/Reste à rembourser en fin de mois.*150,00/).waitFor()
    checkpoint('open-form')
    await page.getByRole('button', { name: 'Enregistrer un remboursement' }).click()
    checkpoint('enter-amount')
    await page.getByLabel(/Montant versé/).fill('100,00')
    checkpoint('record-payment')
    await page.getByRole('button', { name: 'Enregistrer', exact: true }).click()
    checkpoint('check-balance')
    await page.getByText(/Reste à rembourser en fin de mois.*50,00/).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    checkpoint('reopen-sheet')
    await page.getByRole('link', { name: /Charges mobile/ }).click()
    await page.locator('summary').filter({ hasText: /^Note$/ }).click()
    await page.getByLabel('Note', { exact: true }).waitFor()
    checkpoint('assign-personal-purchase')
    await page.getByRole('group', { name: 'Pour qui ?' }).getByRole('button', { name: 'mobile-b' }).click()
    await page.getByRole('button', { name: 'Enregistrer', exact: true }).click()
    await page.getByRole('group', { name: 'Pour qui ?' }).waitFor({ state: 'hidden' })
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=reimbursements')
    await page.getByText(/Reste à rembourser en fin de mois.*250,00/).waitFor()
    await page.getByText('Pour mobile-b', { exact: true }).waitFor()
    checkpoint('december-stationery')
    await page.route('**/api/months/' + monthId, async route => {
      const response = await route.fetch()
      await route.fulfill({ response, json: { ...await response.json(), month: 12, label: 'Décembre 2026' } })
    })
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=overview')
    const stamp = page.locator('.cw-paper-stamp')
    await stamp.waitFor()
    await stamp.evaluate(img => img.decode())
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    checkpoint('open-monthly-spending')
    await page.getByText('Dépenses du mois', { exact: true }).click()
    await page.getByLabel('Afficher les comptes de').waitFor()
    checkpoint('open-december-picker')
    await page.getByRole('button', { name: /Choisir un mois/ }).click()
    await page.getByRole('heading', { name: 'Choisir un mois', exact: true }).waitFor()
  } catch (error) {
    const page = browser.contexts()[0]?.pages()[0]
    if (page) {
      console.error('Page:', new URL(page.url()).pathname, await page.locator('body').innerText())
      await page.screenshot({ path: '.lighthouseci/mobile-failure.png' }).catch(() => {})
    }
    throw error
  } finally { await browser.close() }
}

testPhone().catch(err => {
  if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, 'stage=' + stage + '\n')
  console.error(err)
  process.exitCode = 1
})
