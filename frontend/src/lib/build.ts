/**
 * Identité de l'interface livrée (audit du 30 octobre, T1) : le commit et la version viennent de
 * l'image (Dockerfile, arguments BUILD et RELEASE) ; « dev » hors image. Comparée au build de
 * l'API (/api/health), elle dit si l'interface ouverte est celle que le serveur attend.
 */
declare const __SETLINE_BUILD__: string
declare const __SETLINE_BUILT_AT__: string

export const UI_BUILD: string = typeof __SETLINE_BUILD__ === 'string' ? __SETLINE_BUILD__ : 'dev'
export const UI_BUILT_AT: string = typeof __SETLINE_BUILT_AT__ === 'string' ? __SETLINE_BUILT_AT__ : ''

/** Interface et serveur issus du même build ; inconnu (null) si l'un des deux est « dev ». */
export function sameBuild(ui: string, server: string | null | undefined): boolean | null {
  if (!server || ui === 'dev' || server === 'dev') return null
  return ui === server
}
