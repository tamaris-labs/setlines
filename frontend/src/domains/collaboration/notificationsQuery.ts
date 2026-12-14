import { api } from '../../api'

/** Requête des notifications, partagée par la coque (pastille) et l'écran : hors de l'écran, pour
 * ne pas le charger au démarrage (1.0.3) */
export const notificationsQuery = { queryKey: ['notifications'], queryFn: api.notifications.get, refetchInterval: 60_000 }
