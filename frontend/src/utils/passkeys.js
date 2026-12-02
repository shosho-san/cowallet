function decodeBase64Url(value) {
  const padded = value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - value.length % 4) % 4)
  const binary = atob(padded)
  return Uint8Array.from(binary, char => char.charCodeAt(0))
}

function encodeBase64Url(buffer) {
  const bytes = new Uint8Array(buffer)
  let binary = ''
  bytes.forEach(byte => { binary += String.fromCharCode(byte) })
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '')
}

function serializeCredential(credential) {
  const response = credential.response
  const serializedResponse = {
    clientDataJSON: encodeBase64Url(response.clientDataJSON),
  }
  if (response.attestationObject) serializedResponse.attestationObject = encodeBase64Url(response.attestationObject)
  if (response.authenticatorData) serializedResponse.authenticatorData = encodeBase64Url(response.authenticatorData)
  if (response.signature) serializedResponse.signature = encodeBase64Url(response.signature)
  if (response.userHandle) serializedResponse.userHandle = encodeBase64Url(response.userHandle)
  if (response.getTransports) serializedResponse.transports = response.getTransports()
  return {
    id: credential.id,
    rawId: encodeBase64Url(credential.rawId),
    type: credential.type,
    response: serializedResponse,
    clientExtensionResults: credential.getClientExtensionResults(),
    authenticatorAttachment: credential.authenticatorAttachment,
  }
}

export async function getPasskeyAssertion(options) {
  const publicKey = {
    ...options,
    challenge: decodeBase64Url(options.challenge),
    allowCredentials: (options.allowCredentials || []).map(item => ({ ...item, id: decodeBase64Url(item.id) })),
  }
  const credential = await navigator.credentials.get({ publicKey })
  if (!credential) throw new Error('Passkey verification was cancelled')
  return serializeCredential(credential)
}

export async function createPasskey(options) {
  const publicKey = {
    ...options,
    challenge: decodeBase64Url(options.challenge),
    user: { ...options.user, id: decodeBase64Url(options.user.id) },
    excludeCredentials: (options.excludeCredentials || []).map(item => ({ ...item, id: decodeBase64Url(item.id) })),
  }
  const credential = await navigator.credentials.create({ publicKey })
  if (!credential) throw new Error('Passkey creation was cancelled')
  return serializeCredential(credential)
}
