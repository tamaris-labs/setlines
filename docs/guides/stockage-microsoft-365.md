# Fichiers des projets dans SharePoint et OneDrive (version Pro, 1.0.3)

Pour l'administration de l'organisation et son service informatique. Les fichiers de chaque projet
vivent dans SharePoint ou OneDrive, **lus et écrits au nom de chaque personne** : chacun relie son
propre compte Microsoft 365, et Setlines n'y voit que ce que cette personne peut voir. Aucun compte
d'application qui verrait tout, aucune copie des fichiers. Il faut la licence Pro (fonction
« documents_m365 ») ; sans elle, le choix Microsoft 365 n'est pas proposé, et une organisation qui
l'avait retrouve ses fichiers dans Setlines, sans que rien ne soit effacé chez Microsoft 365.

## 1. Dans Entra ID

Inscriptions d'applications › Nouvelle inscription, une application **dédiée** à Setlines (pas
celle de la connexion unique) :

- **Types de comptes** : ce seul annuaire ;
- **URI de redirection** (Web) : l'adresse de retour affichée par Setlines
  (`https://<votre setlines>/api/documents/callback`) ;
- **Autorisations de l'API** › Microsoft Graph › **déléguées** : `Files.ReadWrite.All`,
  `User.Read`, `offline_access`. Selon la politique de l'annuaire, un administrateur donne une fois
  son **consentement** pour l'organisation ; sinon chacun consent à la première connexion ;
- **Certificats et secrets** : un secret client ; noter sa date d'échéance.

Noter l'**identifiant de l'annuaire** (ou un domaine vérifié) et l'**identifiant d'application**.
Un domaine fédéré par ADFS fonctionne sans rien de plus : Entra renvoie vers ADFS pour la connexion.

## 2. Dans Setlines

Réglages › Stockage, bloc **Fichiers des projets** :

1. Choisir **Microsoft 365** ;
2. **Adresse SharePoint** de l'organisation (`https://<organisation>.sharepoint.com`) : seuls les
   dossiers de cet hôte et des OneDrive de l'organisation (`<organisation>-my.sharepoint.com`)
   peuvent être reliés ;
3. **Annuaire Entra**, **identifiant** et **secret** de l'application ; cocher « Ranger les
   fichiers des projets dans Microsoft 365 », puis enregistrer ;
4. Relier son propre compte (Mes sessions), puis coller l'adresse d'un **dossier racine**
   (facultatif) : chaque nouveau projet y reçoit son dossier.

## 3. Au quotidien

- Le responsable d'un projet crée son dossier ou relie un dossier existant en collant son adresse,
  ou un lien de partage réservé à l'organisation. Un lien « toute personne disposant du lien » est
  refusé : c'est un secret, pas une adresse.
- Chacun relie une fois son compte ; il ne voit et ne dépose que ce que Microsoft 365 lui permet.
  Les pièces jointes des tâches vont dans le sous-dossier « Tâches ».
- Les dépôts au-delà de 4 Mo passent par une session d'envoi de Microsoft 365 ; un fichier du même
  nom n'est jamais écrasé.
- Au départ d'une personne, ses jetons sont supprimés ; « Délier mon compte » les retire aussitôt.

## 4. Ce que Setlines garde

Le jeton chiffré de chaque personne, le nom de son compte Microsoft 365 et, pour chaque projet, la
référence stable du dossier relié (identifiants du lecteur et de l'élément), son nom et son adresse
d'ouverture. Ni contenu, ni liste de fichiers. Appels sortants : `login.microsoftonline.com` et
`graph.microsoft.com`, plus l'hôte SharePoint de l'organisation pour les gros dépôts.
