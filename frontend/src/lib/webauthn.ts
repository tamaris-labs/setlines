/**
 * Passkeys côté navigateur, partagé par l'application et la console (0.7.0) : conversion des
 * options reçues du serveur (base64url) vers les objets de WebAuthn, et des réponses de
 * l'authentificateur vers du JSON. Sans `tr()` : la console n'a pas de traductions ; l'application
 * traduit les messages de `reason()`.
 */

export function fromB64url(text: string): ArrayBuffer {
  const base64 = text.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (text.length % 4)) % 4)
  const raw = atob(base64)
  const bytes = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
  return bytes.buffer
}

export function toB64url(buffer: ArrayBuffer | null): string {
  if (!buffer) return ''
  const bytes = new Uint8Array(buffer)
  let raw = ''
  for (const byte of bytes) raw += String.fromCharCode(byte)
  return btoa(raw).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

export const supported = () => typeof window !== 'undefined' && 'PublicKeyCredential' in window

type Json = Record<string, unknown>

export function creationOptions(publicKey: Json): PublicKeyCredentialCreationOptions {
  const user = publicKey.user as { id: string; name: string; displayName: string }
  return {
    ...(publicKey as unknown as PublicKeyCredentialCreationOptions),
    challenge: fromB64url(publicKey.challenge as string),
    user: { ...user, id: fromB64url(user.id) },
    excludeCredentials: ((publicKey.excludeCredentials as { id: string }[]) ?? []).map((c) => ({
      type: 'public-key',
      id: fromB64url(c.id),
    })),
  }
}

export function requestOptions(publicKey: Json): PublicKeyCredentialRequestOptions {
  // Connexion sans identifiant : liste vide, la passkey découvrable dit qui elle est ; après un
  // lien, le serveur nomme les passkeys de la personne
  return {
    ...(publicKey as unknown as PublicKeyCredentialRequestOptions),
    challenge: fromB64url(publicKey.challenge as string),
    allowCredentials: ((publicKey.allowCredentials as { id: string }[]) ?? []).map((c) => ({
      type: 'public-key',
      id: fromB64url(c.id),
    })),
  }
}

export async function create(publicKey: Json): Promise<Json> {
  const credential = (await navigator.credentials.create({ publicKey: creationOptions(publicKey) })) as PublicKeyCredential
  const response = credential.response as AuthenticatorAttestationResponse
  return {
    id: credential.id,
    rawId: toB64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toB64url(response.clientDataJSON),
      attestationObject: toB64url(response.attestationObject),
    },
  }
}

export async function assert(publicKey: Json): Promise<Json> {
  const credential = (await navigator.credentials.get({ publicKey: requestOptions(publicKey) })) as PublicKeyCredential
  const response = credential.response as AuthenticatorAssertionResponse
  return {
    id: credential.id,
    rawId: toB64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: toB64url(response.clientDataJSON),
      authenticatorData: toB64url(response.authenticatorData),
      signature: toB64url(response.signature),
      userHandle: toB64url(response.userHandle),
    },
  }
}

/** La personne a fermé la fenêtre du système (ou le délai est passé) : pas une erreur à afficher en rouge. */
export function cancelled(error: unknown): boolean {
  return error instanceof DOMException && (error.name === 'NotAllowedError' || error.name === 'AbortError')
}

/** Message lisible pour un refus du navigateur (annulation, délai, appareil sans passkey). */
export function reason(error: unknown): string {
  if (error instanceof DOMException) {
    if (error.name === 'NotAllowedError' || error.name === 'AbortError') return 'Opération annulée ou délai dépassé : recommencez.'
    if (error.name === 'InvalidStateError') return 'Cette passkey est déjà enregistrée sur cet appareil.'
    if (error.name === 'SecurityError') return 'Le navigateur refuse la passkey pour cette adresse.'
    if (error.name === 'NotSupportedError' || error.name === 'ConstraintError') return 'Cet appareil ne sait pas créer de passkey.'
    return 'Passkey refusée'
  }
  return error instanceof Error && error.message ? error.message : 'Passkey refusée'
}
