/* Run against the disposable Lighthouse container using its real API and built application. */
const assert = require('node:assert/strict')
const { chromium, devices } = require('playwright-core')
const { readFileSync } = require('node:fs')

async function testPhone() {
  const { token, monthId } = JSON.parse(readFileSync(process.argv[2], 'utf8'))
  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const phone = await browser.newContext({ ...devices['Pixel 7'], viewport: { width: 320, height: 640 }, locale: 'fr-FR' })
    const page = await phone.newPage()
    await page.addInitScript(token => {
      localStorage.setItem('token', token)
      localStorage.setItem('user', JSON.stringify({ username: 'mobile-a', userId: 19 }))
      localStorage.setItem('cowallet_lang', 'fr')
    }, token)
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=transactions')
    await page.getByText('Filtres et sélection').click()
    await page.getByRole('button', { name: 'Sélectionner des achats' }).click()
    await page.getByRole('button', { name: 'Sélectionner les achats affichés' }).click()
    await page.getByRole('button', { name: 'Marquer comme commun (2)' }).click()
    await page.getByRole('button', { name: 'Sélectionner des achats' }).waitFor()
    await page.getByLabel('Type de dépense').selectOption('shared')
    await page.getByLabel('Payeur', { exact: true }).selectOption('19')
    await page.getByLabel('État du remboursement').selectOption('partial')
    await page.getByRole('button', { name: /Courses mobile/ }).click()
    await page.getByLabel('Note', { exact: true }).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    await page.goto('http://127.0.0.1:8000/months/' + monthId + '?tab=reimbursements')
    await page.getByText(/Reste à rembourser en fin de mois.*150,00/).waitFor()
    await page.getByRole('button', { name: 'Enregistrer un remboursement' }).click()
    await page.getByLabel(/Montant versé/).fill('100,00')
    await page.getByRole('button', { name: 'Enregistrer', exact: true }).click()
    await page.getByText(/Reste à rembourser en fin de mois.*50,00/).waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    await page.getByRole('link', { name: /Courses mobile/ }).click()
    await page.getByLabel('Note', { exact: true }).waitFor()
  } finally { await browser.close() }
}

testPhone().catch(err => { console.error(err); process.exitCode = 1 })
