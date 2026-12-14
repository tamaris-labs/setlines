# Passer une instance de la version Pro au socle

Le passage se fait **par la licence**, sans
procédure nouvelle. On ne réinstalle rien, on n'efface rien.

## Ce qui se passe

Une instance Pro sans licence en cours se comporte comme le socle. Il suffit de laisser la licence
arriver à échéance, ou de ne pas la renouveler :

| Jours après l'échéance (`not_after`) | Effet |
|---|---|
| 0 à 29 | Rien ne change (délai de grâce). |
| 30 à 74 | L'administration de l'organisation voit un avertissement. |
| 75 à 89 | Tout le monde voit l'avertissement, masquable pour la journée. |
| 90 et après | Les liaisons Pro s'arrêtent : connecteurs (SharePoint et OneDrive, Jira, SCIM, webhooks…), écriture par l'API et les assistants, modules Pro. Leurs routes répondent « introuvable ». |

Une licence d'essai n'a pas de délai : rappel à l'administration les 7 derniers jours, arrêt le
lendemain de l'échéance.

## Ce qui reste

- **Rien n'est effacé ni masqué** de ce que la Pro a apporté. Les projets, les tâches et les
  commentaires restent lisibles, avec les fichiers rangés dans Setlines et les données venues des
  connecteurs. Exemples : compétences, absences importées, avancement Jira déjà lu.
- Les fichiers rangés dans SharePoint ou OneDrive restent chez Microsoft 365 et n'y sont pas
  touchés. Dans Setlines, le panneau Fichiers revient aux dossiers de Setlines ; tout revient si la
  licence revient.
- Toutes les fonctions du socle continuent normalement.

## Ce qu'il ne faut pas faire

- **Ne pas remettre l'image du socle sur la même base.** La base garde les migrations de la
  branche « pro » (`app/pro/migrations`), que l'image du socle ne connaît pas : sa montée de schéma
  s'arrêterait. On garde l'image Pro, sans licence.
- Ne pas supprimer le fichier de licence à la main pour « accélérer » : sans fichier, l'instance
  passe aussitôt au socle, sans les avertissements prévus. Pour un arrêt immédiat voulu, la console
  **révoque** la licence (avertissements sautés, liaisons arrêtées, rien d'effacé).

## Revenir à la Pro

Il suffit de déposer une licence valide (console, ou `python -m app.pro.licence deposer <fichier>`
par l'agent). Les liaisons reprennent là où elles s'étaient arrêtées : rien n'a été effacé, aucun
connecteur n'est à reconfigurer.

## Voir aussi

- Phases d'échéance de la licence : `grace`, `admin_notice`, `all_notice`, `stopped`.
