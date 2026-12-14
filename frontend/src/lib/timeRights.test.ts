import { describe, expect, it } from 'vitest'

import { timeDenied, timeDeniedMessage } from './timesheet'

/** Même forme que `ApiError` (api.ts) : un message et un `status`. */
const apiError = (status: number) => Object.assign(new Error('x'), { status })

describe('droits sur les temps passés (B-14)', () => {
  it('un refus 403 s’affiche explicitement', () => {
    expect(timeDenied(apiError(403))).toBe(true)
    expect(timeDeniedMessage()).toContain('contributeurs')
  })
  it('un projet introuvable ou une autre erreur n’est pas un refus', () => {
    expect(timeDenied(apiError(404))).toBe(false)
    expect(timeDenied(new Error('réseau'))).toBe(false)
    expect(timeDenied(null)).toBe(false)
  })
})
