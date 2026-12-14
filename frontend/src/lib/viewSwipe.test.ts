import { describe, expect, it } from 'vitest'

import { adjacentViews } from './viewSwipe'

const tabs = ['synthese', 'travail', 'echanges'].map((id) => ({ id }))

describe('balayage entre les vues', () => {
  it('va à la vue suivante vers la gauche, à la précédente vers la droite', () => {
    expect(adjacentViews(tabs, 'travail')).toEqual({ left: { id: 'echanges' }, right: { id: 'synthese' } })
  })

  it("s'arrête aux deux bouts, sans boucler", () => {
    expect(adjacentViews(tabs, 'synthese').right).toBeUndefined()
    expect(adjacentViews(tabs, 'echanges').left).toBeUndefined()
  })

  it('ne mène nulle part depuis une vue absente des onglets (sans droit)', () => {
    expect(adjacentViews(tabs, 'budget')).toEqual({})
  })
})
