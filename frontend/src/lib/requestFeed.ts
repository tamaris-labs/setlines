import type { AttachmentItem, CommentItem, Thread, ThreadEvent } from '../api'

/** Entrées montrées d'emblée dans le fil d'une demande ; les plus anciennes se déplient. */
export const FEED_SHOWN = 20

export type FeedEntry =
  | { type: 'event'; at: string; id: string; item: ThreadEvent }
  | { type: 'message'; at: string; id: string; item: CommentItem }
  | { type: 'file'; at: string; id: string; item: AttachmentItem }

/**
 * Le fil d'une demande (0.5.3) : événements, messages et pièces jointes dans l'ordre où ils sont
 * arrivés, le plus récent en bas ; à date égale, par identifiant, comme le serveur.
 */
export function feedEntries(t: Pick<Thread, 'events' | 'comments' | 'attachments'>): FeedEntry[] {
  const out: FeedEntry[] = [
    ...(t.events ?? []).map((item) => ({ type: 'event' as const, at: item.created_at, id: item.id, item })),
    ...t.comments.map((item) => ({ type: 'message' as const, at: item.created_at, id: item.id, item })),
    ...t.attachments.map((item) => ({ type: 'file' as const, at: item.created_at, id: item.id, item })),
  ]
  return out.sort((a, b) => {
    const d = Date.parse(a.at) - Date.parse(b.at)
    return d !== 0 ? d : a.id < b.id ? -1 : a.id > b.id ? 1 : 0
  })
}
