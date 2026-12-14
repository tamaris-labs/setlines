import { useId, type ReactNode } from 'react'

/**
 * Un groupe de la fiche du projet (Paramètres, #498) : un titre discret, puis ses champs qui
 * passent à la ligne avec de l'air autour ; les groupes se séparent par un filet.
 */
export function SettingsGroup({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 border-t border-line px-5 py-4 first:border-t-0">
      <h3 id={id} className="m-0 text-[length:var(--sl-text-min)] font-semibold tracking-[0.06em] text-muted uppercase">
        {title}
      </h3>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3">{children}</div>
    </section>
  )
}
