import type { ReactNode } from 'react'

/**
 * Consigne selon l'appareil (lot DC, mobile, S2) : la souris et le clavier au-dessus du point de
 * rupture `lg`, le doigt en dessous (« Clic droit » devient « Appui long »). Le texte d'ordinateur
 * reste tel quel ; sans `touch`, rien ne s'affiche au téléphone.
 */
export function ByDevice({ pointer, touch }: { pointer: ReactNode; touch?: ReactNode }) {
  return (
    <>
      <span className="max-lg:hidden">{pointer}</span>
      {touch && <span className="lg:hidden">{touch}</span>}
    </>
  )
}
