import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'

import { api, ApiError, type AccountType, type Persona } from '../../api'
import { Logo } from '../../components/Logo'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, cardBox, itemBox } from '../../components/ui/Card'
import { Field, Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { accountLabel } from '../../lib/access'
import { cn } from '../../lib/cn'
import { loginMode, splitPersonas } from '../../lib/demoEntry'
import { availablePaths, DEMO_PATHS, setDemoPath, type PathKey } from '../../lib/demoPaths'
import { DemoEntry } from './DemoEntry'
import { switchSession } from '../../lib/session'
import { landingAfterLogin } from '../../lib/organisationChoice'
import { LOGIN_PRESET_HINT, PRESET_LABEL, setDemoPreset, type Preset } from '../../lib/modules'
import { chooseLang, lang, tr } from '../../lib/i18n'
import { PRODUIT } from '../../lib/produit'
import { assert, cancelled, reason, supported } from '../../lib/webauthn'
import { MaintenanceBanner } from '../../components/MaintenanceBanner'

const groups: { type: AccountType; title: string; hint: string }[] = [
  { type: 'member', title: tr('Membres de l’organisation'), hint: tr('Agents : de l’administratrice au simple lecteur') },
  { type: 'guest', title: tr('Invités'), hint: tr('Partenaires, AMO, clients, élus : un ou quelques projets') },
  { type: 'vendor', title: tr('Prestataires'), hint: tr('Fournisseurs : seulement les tâches confiées à leur entreprise') },
]

const ssoMessages: Record<string, string> = {
  inconnu: tr('Votre compte n’a pas encore accès à Setlines : demandez à l’administration de votre organisation de vous inviter.'),
  domaine: tr('Cette adresse n’est pas acceptée pour la connexion unique de cette organisation.'),
  expire: tr('Votre accès a expiré ou a été retiré.'),
  non_verifie: tr('Votre fournisseur d’identité ne garantit pas votre adresse de courriel : demandez à l’administration de vérifier la connexion unique.'),
  deja_lie: tr('Ce compte Setlines est déjà lié à une autre identité de ce fournisseur : demandez à l’administration de votre organisation.'),
  obligatoire: tr('Votre organisation demande la connexion unique : utilisez son bouton ci-dessous.'),
  annule: tr('Connexion annulée.'),
  indisponible: tr('La connexion unique est momentanément indisponible : utilisez le lien par courriel.'),
  erreur: tr('La connexion unique n’a pas abouti. Réessayez, ou utilisez le lien par courriel.'),
}

const EMAIL = /\S+@\S+\.\S+/

/**
 * Connexion par lien envoyé par courriel. En démonstration (audit du 30 octobre, A08) : l'entrée
 * par profil d'abord, profils recommandés au premier plan, le courriel replié en dessous ;
 * ailleurs, rien ne change.
 */
/** Demande d'accès à la démonstration, sur le site (rc.19) */
const ACCESS = 'https://setlines.fr/contact.html?objet=demo'

export function LoginPage() {
  const qc = useQueryClient()
  const personas = useQuery({ queryKey: ['personas'], queryFn: api.auth.personas, retry: false })
  const mode = loginMode(personas)
  const expired = window.location.hash.includes('lien=expire')
  const ssoProblem = /sso=(\w+)/.exec(window.location.hash)?.[1]
  const invitation = /invitation=(ok|invalide)/.exec(window.location.hash)?.[1]
  // Titre de l'onglet propre à la page (RGAA 8.6, 0.9.1), comme les écrans du cadre (Shell)
  useEffect(() => {
    const app = document.querySelector<HTMLMetaElement>('meta[name="application-name"]')?.content || PRODUIT
    document.title = tr('{tabTitle} · {app}', { tabTitle: tr('Connexion'), app })
  }, [])
  // Lien ouvert, second facteur attendu (lot EK) : seule la saisie du code est proposée
  const [askCode, setAskCode] = useState(() => /[?&]code=1\b/.test(window.location.hash))

  const signIn = useMutation({
    mutationFn: ({ p }: { p: Persona; path?: PathKey }) => api.auth.demo(p.user.id),
    onSuccess: (me, { p, path }) => {
      // Chaque organisation de démonstration s'ouvre dans son propre mode ; un parcours de l'entrée
      // simple (1.1.1) dans le sien (la petite équipe : menu réduit)
      setDemoPreset(path ? DEMO_PATHS[path].mode : null)
      setDemoPath(path ?? null)
      switchSession(qc, me)
      window.location.hash = '#/?accueil'
      // Un profil de la démo anglaise ouvre l'interface en anglais, et inversement (0.2.1, L1)
      if (p.lang && p.lang !== lang()) chooseLang(p.lang)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <>
    <MaintenanceBanner />
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-8 px-4 py-10 lg:py-16">
      <header className="flex flex-col gap-3">
        <span className="flex items-center gap-2.5 text-brand">
          <Logo size={28} />
          <span className="text-[length:var(--sl-page-title)] font-semibold tracking-tight text-ink">{tr('setlines')}</span>
        </span>
        <h1 className="m-0 text-[2.4em] leading-tight font-display-style">{tr('Prendre la vague au bon moment.')}</h1>
        <p className="m-0 max-w-2xl text-[length:var(--sl-text)] text-muted">{tr('Portefeuille, planning et arbitrage de projets, pour les petites équipes comme pour les grandes organisations publiques ou privées.')}</p>
      </header>

      {expired && (
        <p role="alert" className="m-0 rounded-ui border border-swell/40 bg-swell/10 px-4 py-3 text-swell">{tr('Ce lien de connexion a expiré ou a déjà servi. Demandez-en un nouveau ci-dessous.')}</p>
      )}

      {ssoProblem && (
        <p role="alert" className="m-0 rounded-ui border border-swell/40 bg-swell/10 px-4 py-3 text-swell">
          {ssoMessages[ssoProblem] ?? ssoMessages.erreur}
        </p>
      )}

      {invitation === 'ok' && (
        <p role="status" className="m-0 rounded-ui border border-calm/40 bg-calm/10 px-4 py-3 text-calm">{tr('Bienvenue : choisissez un profil. Les données sont fictives et remises à zéro chaque nuit.')}</p>
      )}
      {invitation === 'invalide' && (
        <p role="alert" className="m-0 rounded-ui border border-swell/40 bg-swell/10 px-4 py-3 text-swell">{tr('Ce lien n’est plus valable (échu, remplacé ou révoqué).')}{' '}<a href={ACCESS}>{tr('Demander un nouvel accès')}</a>
        </p>
      )}

      {askCode && <CodeCard onRestart={() => setAskCode(false)} />}

      {!askCode && mode === 'demo-invite' && (
        <p role="alert" className={`m-0 ${itemBox} px-4 py-3`}>{tr('La démonstration est accessible sur demande : un lien personnel vous est envoyé aussitôt par courriel. Vous l’avez reçu ? Ouvrez-le.')}{' '}<a href={ACCESS}>{tr('Demander l’accès')}</a>
        </p>
      )}

      {!askCode && mode === 'loading' && (
        <p role="status" aria-live="polite" className="m-0 text-muted">{tr('Chargement…')}</p>
      )}

      {!askCode && mode === 'standard' && <EmailCard passkey />}

      {!askCode && mode === 'demo-error' && (
        <>
          <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-ui border border-swell/40 bg-swell/10 px-4 py-3">
            <span className="text-swell">{tr('Les profils de démonstration n’ont pas pu être chargés.')}</span>
            <Button size="sm" variant="secondary" disabled={personas.isFetching} onClick={() => personas.refetch()}>
              {personas.isFetching ? tr('Nouvel essai…') : tr('Réessayer')}
            </Button>
          </div>
          <EmailCard />
        </>
      )}

      {!askCode && mode === 'demo' && personas.data && (
        <>
          {/* La démo de l'autre langue se trouve depuis la page (0.2.1, L1) ; « English » en
              français, « Français » en anglais (dictionnaire) */}
          <p className="m-0">
            <button type="button" className="sl-link bg-transparent p-0" onClick={() => chooseLang(lang() === 'en' ? 'fr' : 'en')}>
              {tr('English version of the demonstration')}
            </button>
          </p>
          <DemoProfiles list={ofLang(personas.data)} disabled={signIn.isPending} onPick={(p, path) => signIn.mutate({ p, path })} />
          <details className={`${cardBox} lg:max-w-xl`} open={expired || Boolean(ssoProblem)}>
            <summary className="cursor-pointer px-5 py-3 font-semibold">{tr('Se connecter avec une adresse électronique')}</summary>
            <div className="border-t border-line">
              <EmailCard bare />
            </div>
          </details>
        </>
      )}
    </main>
    </>
  )
}

/**
 * Démonstration : l'entrée simple d'abord (1.1.1 : public ou privé, petite équipe ou toute
 * l'organisation), puis « Tous les profils », l'entrée d'avant : profils recommandés, formation,
 * chaque organisation et tous ses profils.
 */
function DemoProfiles({ list, disabled, onPick }: { list: Persona[]; disabled: boolean; onPick: (p: Persona, path?: PathKey) => void }) {
  const { recommended, training, organisations } = splitPersonas(list)
  const simple = availablePaths(list).length > 0
  return (
    <section aria-labelledby="demo-title" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="demo-title" className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Démonstration : choisir un profil')}</h2>
        <p className="m-0 max-w-3xl text-muted">{tr('Aucune inscription : entrez sous une personne fictive et parcourez l’outil avec ses droits. Données fictives, remises à zéro chaque nuit ; changez de profil à tout moment depuis le menu du compte.')}</p>
      </div>
      <DemoEntry list={list} disabled={disabled} onEnter={onPick} />
      <details className={cardBox} open={!simple}>
        <summary className="cursor-pointer px-5 py-3 font-semibold">{tr('Tous les profils')}{' '}<span className="font-normal text-muted">{tr('· {length}, dont invités et prestataires', { length: list.length })}</span>
        </summary>
        <div className="flex flex-col gap-5 border-t border-line px-5 py-4">
          {recommended.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {recommended.map((p) => (
                <PersonaButton key={p.user.id} p={p} disabled={disabled} onPick={onPick} featured showOrganisation={organisations.length > 1} />
              ))}
            </div>
          )}
          {training.length > 0 && (
            <div className="flex flex-col gap-2">
              <h3 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">
                {tr('Formation')} <span className="font-normal text-muted">· {tr('Binôme : monter et lancer un projet')}</span>
              </h3>
              {/* Un binôme par ligne (audit visuel 0.1.11) : rangés par projet à monter, deux colonnes */}
              <div className="grid gap-3 sm:grid-cols-2">
                {[...training].sort((a, b) => (a.practice ?? '').localeCompare(b.practice ?? '') || a.user.name.localeCompare(b.user.name)).map((p) => (
                  <PersonaButton key={p.user.id} p={p} disabled={disabled} onPick={onPick} />
                ))}
              </div>
            </div>
          )}
          {organisations.map(({ name, people }) => {
            const preset = people[0]?.preset as Preset | undefined
            return (
              <div key={name} className="flex flex-col gap-3">
                {organisations.length > 1 && (
                  <div className="flex flex-col gap-0.5 border-b border-line pb-2">
                    <h3 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">
                      {name}
                      {preset && PRESET_LABEL[preset] && <span className="font-normal text-muted">{tr('· taille {PRESET_LABEL}', { PRESET_LABEL: PRESET_LABEL[preset] })}</span>}
                    </h3>
                    {preset && LOGIN_PRESET_HINT[preset] && <span className="text-[length:var(--sl-text-small)] text-muted">{LOGIN_PRESET_HINT[preset]}</span>}
                  </div>
                )}
                {groups.map((g) => {
                  const shown = people.filter((p) => p.account_type === g.type)
                  if (!shown.length) return null
                  return (
                    <div key={g.type} className="flex flex-col gap-2">
                      <h4 className="m-0 font-semibold">
                        {g.title} <span className="font-normal text-muted">· {g.hint}</span>
                      </h4>
                      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                        {shown.map((p) => (
                          <PersonaButton key={p.user.id} p={p} disabled={disabled} onPick={onPick} />
                        ))}
                      </div>
                    </div>
                  )
                })}
              </div>
            )
          })}
        </div>
      </details>
    </section>
  )
}

function PersonaButton({
  p,
  disabled,
  onPick,
  featured = false,
  showOrganisation = false,
}: {
  p: Persona
  disabled: boolean
  onPick: (p: Persona) => void
  featured?: boolean
  showOrganisation?: boolean
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => onPick(p)}
      className={cn(
        'flex flex-col items-start gap-1.5 rounded-ui border bg-surface p-4 text-left transition-colors hover:border-accent focus-visible:border-accent',
        featured ? 'border-line-strong' : 'border-line',
      )}
    >
      <span className="flex w-full items-center justify-between gap-2">
        <span className="font-semibold">{p.user.name}</span>
        {p.account_type !== 'member' && <Badge tone={p.account_type === 'vendor' ? 'swell' : 'accent'}>{accountLabel[p.account_type]}</Badge>}
      </span>
      {p.user.title && <span className="text-muted">{p.user.title}</span>}
      {featured && p.recommended && <span>{tr(p.recommended)}</span>}
      {p.group === 'formation' && p.practice && <span>{tr('Projet à monter : {name}', { name: p.practice })}</span>}
      <span className={cn('text-[length:var(--sl-text-small)]', featured && 'text-muted')}>{tr(p.summary)}</span>
      {showOrganisation && p.organisation && <span className="text-[length:var(--sl-text-small)] text-muted">{p.organisation}</span>}
    </button>
  )
}

/**
 * Passkey (0.7.0) : connexion d'un geste, sans lien ni code, ou second facteur après un lien.
 * Une fenêtre fermée par la personne n'est pas une erreur ; un refus s'annonce près du bouton.
 */
function PasskeyButton({ afterLink = false, label }: { afterLink?: boolean; label: string }) {
  const qc = useQueryClient()
  const [problem, setProblem] = useState('')
  const [info, setInfo] = useState('')
  const go = useMutation({
    mutationFn: async () => {
      const options = afterLink ? await api.auth.secondFactorPasskeyOptions() : await api.auth.passkeyOptions()
      const credential = await assert(options.publicKey)
      return afterLink
        ? api.auth.secondFactorPasskey(options.challenge_id, credential)
        : api.auth.passkey(options.challenge_id, credential)
    },
    onSuccess: (me) => {
      switchSession(qc, me)
      window.location.hash = landingAfterLogin(me)
    },
    onError: (e: unknown) => {
      if (cancelled(e)) setInfo(tr('Connexion annulée. Vous pouvez réessayer.'))
      else if (e instanceof ApiError && (e.code === 'passkey.refused' || e.status === 401))
        setProblem(
          afterLink
            ? tr('Cette passkey n’a pas été reconnue. Saisissez votre code, ou demandez un nouveau lien.')
            : tr('Cette passkey n’a pas été reconnue. Utilisez le lien de connexion, ou ajoutez-la depuis un appareil déjà connecté.'),
        )
      else setProblem(e instanceof ApiError ? e.message : tr(reason(e)))
    },
  })
  return (
    <div className="flex flex-col gap-2">
      <Button
        variant="secondary"
        className="w-full"
        busy={go.isPending}
        onClick={() => {
          setProblem('')
          setInfo('')
          go.mutate()
        }}
      >{label}</Button>
      {go.isPending && <p role="status" className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Validation avec votre appareil en cours…')}</p>}
      {info && <p role="status" className="m-0 text-[length:var(--sl-text-small)] text-muted">{info}</p>}
      {problem && <p role="alert" className="m-0 text-[length:var(--sl-text-small)] text-swell">{problem}</p>}
    </div>
  )
}

/** Second facteur (lot EK) : le code de l'application d'authentification, ou un code de secours. */
function CodeCard({ onRestart }: { onRestart: () => void }) {
  const qc = useQueryClient()
  const [code, setCode] = useState('')
  const [expired, setExpired] = useState(false)
  const check = useMutation({
    mutationFn: () => api.auth.secondFactor(code.trim()),
    onSuccess: (me) => {
      switchSession(qc, me)
      window.location.hash = landingAfterLogin(me)
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.status === 401) setExpired(true)
      else toast.error(e.message)
      setCode('')
    },
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (code.trim().length >= 6) check.mutate()
  }
  const restart = () => {
    window.location.hash = '#/connexion'
    onRestart()
  }
  return (
    <Card className="flex flex-col gap-4 p-5 lg:max-w-xl">
      <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Code de vérification')}</h2>
      {expired ? (
        <>
          <p role="alert" className="m-0">{tr('Cette connexion a expiré : demandez un nouveau lien.')}</p>
          <Button variant="secondary" className="self-start" onClick={restart}>{tr('Demander un nouveau lien')}</Button>
        </>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-3">
          {supported() && (
            <div className="flex flex-col gap-2 border-b border-line pb-4">
              <PasskeyButton afterLink label={tr('Utiliser ma passkey')} />
              <span className="text-center text-[length:var(--sl-text-small)] text-muted">{tr('ou')}</span>
            </div>
          )}
          <Field
            label={tr('Code à six chiffres')}
            hint={tr('Ouvrez votre application d’authentification. Sans votre téléphone, saisissez l’un de vos codes de secours.')}
          >
            {(id, hint) => (
              <Input id={id} aria-describedby={hint} autoComplete="one-time-code" autoFocus maxLength={20} value={code} onChange={(e) => setCode(e.target.value)} />
            )}
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={check.isPending || code.trim().length < 6}>{tr('Valider le code')}</Button>
            <Button variant="ghost" onClick={restart}>{tr('Recommencer la connexion')}</Button>
          </div>
        </form>
      )}
    </Card>
  )
}

/** Connexion par lien envoyé par courriel (et connexion unique de l'organisation). */
function EmailCard({ bare = false, passkey = false }: { bare?: boolean; passkey?: boolean }) {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState<{ link: string | null } | null>(null)
  const sso = useQuery({ queryKey: ['sso-buttons'], queryFn: () => api.sso.buttons(), retry: false })
  // Serveur de plusieurs organisations : le bouton de la sienne apparaît d'après l'adresse
  const domain = /^\S+@(\S+\.\S+)$/.exec(email.trim())?.[1]?.toLowerCase()
  const mine = useQuery({ queryKey: ['sso-buttons', domain], queryFn: () => api.sso.buttons(email.trim()), enabled: Boolean(domain), retry: false })
  const extra = (mine.data ?? []).filter((b) => !(sso.data ?? []).some((g) => g.id === b.id))
  const askLink = useMutation({
    mutationFn: () => api.auth.login(email.trim()),
    onSuccess: (r) => setSent({ link: r.link }),
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (EMAIL.test(email)) askLink.mutate()
  }
  const content = (
    <>
      {!bare && <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Se connecter')}</h2>}
      {((sso.data?.length ?? 0) > 0 || (passkey && supported())) && (
        <div className="flex flex-col gap-2 border-b border-line pb-4">
          {passkey && supported() && <PasskeyButton label={tr('Se connecter avec une passkey')} />}
          {sso.data?.map((b) => (
            <a key={b.id} href={api.sso.startUrl(b.id)} className="flex h-control items-center justify-center gap-2 rounded-ui-sm border border-line-strong bg-surface px-4 font-semibold text-ink no-underline hover:bg-sunken">{tr('Se connecter avec {label}', { label: b.label })}</a>
          ))}
          <span className="text-center text-[length:var(--sl-text-small)] text-muted">{tr('ou')}</span>
        </div>
      )}
      {sent ? (
        <div className="flex flex-col gap-3">
          <p className="m-0">{tr('Si cette adresse a un accès, un lien de connexion vient d’y être envoyé. Il est valable 20 minutes, une seule fois.')}</p>
          {sent.link && (
            <p className="m-0 text-muted">{tr('Démonstration :')}{' '}<a href={sent.link} className="text-accent underline">{tr('ouvrir le lien directement')}</a>
              .
            </p>
          )}
          <Button variant="ghost" className="self-start" onClick={() => setSent(null)}>{tr('Utiliser une autre adresse')}</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-3">
          <Field
            label={tr('Adresse électronique')}
            hint={tr('Pas de mot de passe : vous recevez un lien de connexion. L’adresse ne sert qu’à vous l’envoyer, si elle a un accès ; une adresse inconnue n’est pas enregistrée en clair, seule son empreinte sert à limiter les demandes répétées.')}
          >
            {(id, hint) => <Input id={id} aria-describedby={hint} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          {extra.length > 0 && (
            <div className="flex flex-col gap-2 rounded-ui-sm bg-sunken/60 p-3" aria-live="polite">
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Votre organisation utilise la connexion unique :')}</span>
              {extra.map((b) => (
                <a key={b.id} href={api.sso.startUrl(b.id)} className={linkButton('primary')}>{tr('Se connecter avec {label}', { label: b.label })}</a>
              ))}
            </div>
          )}
          <Button type="submit" variant={extra.length ? 'secondary' : 'primary'} className="self-start" disabled={askLink.isPending || !EMAIL.test(email)}>{tr('Recevoir un lien de connexion')}</Button>
        </form>
      )}
    </>
  )
  if (bare) return <div className="flex flex-col gap-4 p-5">{content}</div>
  return <Card className="flex flex-col gap-4 p-5 lg:max-w-xl">{content}</Card>
}

/** Organisations de démonstration de la langue choisie (rc.20) ; toutes, s'il n'y en a aucune. */
function ofLang(list: Persona[]): Persona[] {
  const want = lang() === 'en' ? 'en' : 'fr'
  const mine = list.filter((p) => (p.lang ?? 'fr') === want)
  return mine.length ? mine : list
}
