// Pick the account once per document. Switching reloads the app so an old form
// or pending request can never pick up the next account's credentials.
const TEST_USER = 'cowallet_test_user'
export const testingAccount = sessionStorage.getItem(TEST_USER) !== null

export function readUser() {
  const value = testingAccount ? sessionStorage.getItem(TEST_USER) : localStorage.getItem('user')
  return value ? JSON.parse(value) : null
}

export function getToken() {
  if (!testingAccount) return localStorage.getItem('token')
  const actor = JSON.parse(localStorage.getItem('user') || 'null')
  return actor && actor.userId === readUser()?.actorId ? actor.token : null
}

export function authHeaders() {
  const token = getToken()
  const headers = token ? { Authorization: `Bearer ${token}` } : {}
  if (testingAccount) headers['X-Cowallet-Test-Account'] = String(readUser()?.userId)
  return headers
}

export function saveUser(user) {
  if (testingAccount) {
    sessionStorage.setItem(TEST_USER, JSON.stringify(user))
  } else {
    localStorage.setItem('token', user.token)
    localStorage.setItem('user', JSON.stringify(user))
  }
}

export function startTestSession(user) {
  sessionStorage.setItem(TEST_USER, JSON.stringify(user))
  window.location.replace('/home')
}

export function clearTestSession() {
  sessionStorage.removeItem(TEST_USER)
}

export function leaveTestSession() {
  clearTestSession()
  window.location.replace('/settings/me')
}

export function getTestPartner(user, config) {
  if (testingAccount || !user || !config?.account_testing || !config.user2_id) return null
  let key
  if (user.userId === config.user1_id) key = 'user2'
  else if (user.userId === config.user2_id) key = 'user1'
  else return null
  return { id: config[key + '_id'], login: config[key + '_login'], name: config[key + '_username'] }
}
