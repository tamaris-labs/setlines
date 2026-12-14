# Fichiers des projets dans Google Drive (version Pro, 1.0.7)

Pour l'administration de l'organisation et son service informatique. Les fichiers de chaque projet
vivent dans le Google Workspace de l'organisation (Mon Drive ou Drive partagé), **lus et écrits au
nom de chaque personne** : chacun relie son propre compte Google, et Setlines n'y voit que ce que
cette personne peut voir. Aucun compte de service, aucune délégation à tout le domaine, aucune
copie des fichiers. Il faut la licence Pro (fonction « documents_google ») ; sans elle, le choix
Google Drive n'est pas proposé, et une organisation qui l'avait retrouve ses fichiers dans
Setlines, sans que rien ne soit effacé chez Google.

## 1. Dans la console Google Cloud

Avec un compte administrateur de l'organisation, dans un projet **dédié** à Setlines :

- **API et services › Bibliothèque** : activer l'**API Google Drive** ;
- **Écran de consentement OAuth** : type d'utilisateur **Interne** (seuls les comptes de
  l'organisation peuvent se relier, sans validation de l'application par Google) ; champs
  d'application `.../auth/drive` et `.../auth/userinfo.email` ;
- **Identifiants › Créer des identifiants › ID client OAuth** : type **Application Web**, URI de
  redirection autorisée : l'adresse de retour affichée par Setlines
  (`https://<votre setlines>/api/documents/callback`) ;
- noter l'**ID client** et le **code secret du client**.

## 2. Dans Setlines

Réglages › Stockage, bloc **Fichiers des projets** :

1. Choisir **Google Drive** ;
2. **Domaine Google Workspace** (`mairie.fr`) : un compte d'un autre domaine, même personnel, est
   refusé à la connexion ;
3. **Identifiant** et **secret** du client ; cocher la case, puis enregistrer ;
4. Relier son propre compte (Mes sessions), puis coller l'adresse d'un **dossier racine**
   (facultatif) : chaque nouveau projet y reçoit son dossier.

## 3. Au quotidien

- Le responsable d'un projet crée son dossier ou relie un dossier existant en collant son adresse
  (`https://drive.google.com/drive/folders/…`, avec ou sans `?usp=sharing`). Seules les adresses de
  Google Drive sont acceptées.
- Chacun relie une fois son compte ; il ne voit et ne dépose que ce que Google Drive lui permet.
  Les pièces jointes des tâches vont dans le sous-dossier « Tâches ».
- Drive accepte deux fichiers du même nom : Setlines, lui, refuse un dépôt dont le nom existe déjà
  dans le dossier. Au-delà de 5 Mo, le dépôt passe par une session de reprise de Google.
- Au départ d'une personne, ses jetons sont supprimés ; « Délier mon compte » les retire aussitôt.

## 4. Ce que Setlines garde

Le jeton chiffré de chaque personne, l'adresse de son compte Google et, pour chaque projet,
l'identifiant du dossier relié, son nom et son adresse d'ouverture. Ni contenu, ni liste de
fichiers. Appels sortants : `accounts.google.com` (connexion, dans le navigateur),
`oauth2.googleapis.com` et `www.googleapis.com`.
