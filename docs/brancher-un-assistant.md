# Brancher un assistant sur Setlines

Version 0.3.3. Un assistant du marché (Claude, ChatGPT, Microsoft Copilot) ou un assistant interne (Open WebUI, LibreChat) peut lire Setlines, et en version Pro y écrire, **au nom d'une personne, avec ses droits et rien de plus**. Il passe par le serveur MCP de l'instance : `https://<votre-instance>/mcp`.

## 1. L'administrateur choisit la politique

**Réglages**, onglet **API et assistants** (groupe Outils, 1.0.8), carte **API et assistants extérieurs** :

| Politique | Effet |
| --- | --- |
| **Interdit** (par défaut) | aucun accès extérieur, ni jeton personnel, ni OAuth |
| **Outils de l’entreprise seulement** | les applications déclarées par l’administrateur ; avec la case « Outil interne sans OAuth », des jetons personnels en lecture, 30 jours au plus, depuis les réseaux indiqués |
| **Outils externes permis** | en plus, les assistants du marché par OAuth, enregistrés seuls |

Réglages communs : lecture seule pour toute l'organisation, projets confidentiels exclus, durée maximale d'un accès (90 jours au plus), réseaux autorisés (adresses ou plages, une par ligne). Une application enregistrée seule peut être bloquée ; chaque accès accordé se retire, par l'administrateur ou par la personne (**Mes sessions**, « Applications autorisées »).

La démonstration publique reste toujours fermée.

## 2. La personne branche son assistant (OAuth)

Dans l'assistant, ajouter un connecteur MCP à l'adresse `https://<votre-instance>/mcp`. L'assistant ouvre une page Setlines : la personne se connecte comme d'habitude (connexion unique ou mot de passe), lit qui demande, où l'accès sera envoyé, pour quelle organisation et combien de temps, puis choisit **Autoriser** ou **Refuser**. L'écriture se coche à part (version Pro).

| Assistant | Où l'ajouter | Mode |
| --- | --- | --- |
| **Claude** (web, ordinateur, téléphone) | Réglages, Connecteurs, « Ajouter un connecteur personnalisé » | automatique (Outils externes permis) |
| **ChatGPT** (Plus, Pro, Business, Enterprise, Edu) | Réglages, Applications, connecteur personnalisé | automatique (Outils externes permis) |
| **Open WebUI** (0.6.31 et suivantes) | Outils, serveur MCP, authentification « OAuth 2.1 » | automatique ; ou « OAuth 2.1 (Static) » avec une application déclarée |
| **Microsoft 365 Copilot** | portail Teams, enregistrement OAuth | application déclarée (identifiant et secret) |
| **Copilot Studio** | outil MCP, authentification manuelle | application déclarée |
| **LibreChat** | `librechat.yaml`, objet `mcpServers` | application déclarée, ou champs vides en automatique |

Les accès durent 30 minutes et se renouvellent seuls pendant 7 jours d'usage, dans la limite de la durée fixée par l'administrateur. Ce que l'assistant lit quitte Setlines et suit les conditions de son fournisseur.

## 3. Déclarer une application (outil interne, Copilot, LibreChat)

**Réglages**, onglet **API et assistants**, carte **API et assistants extérieurs**, « Déclarer une application » : un nom et les adresses de retour exactes que donne l'outil (une par ligne, en https ; `http://127.0.0.1` ou `localhost` pour un outil sur le poste). Setlines rend un identifiant (`slc_…`) et un secret (`sls_…`), affiché une seule fois : les recopier dans l'outil. Une application déclarée ne sert qu'à l'organisation qui l'a déclarée.

Adresses à renseigner dans l'outil :

- serveur MCP : `https://<votre-instance>/mcp` ;
- autorisation : `https://<votre-instance>/oauth/authorize` ;
- jetons : `https://<votre-instance>/oauth/token` ;
- portée : `read`, ou `read write` (version Pro).

## 4. Sans OAuth : le jeton personnel

Toujours possible pour un script ou un outil interne : **Mes sessions**, « Créer un jeton », à coller dans l'outil (en-tête `Authorization: Bearer stl_…`). Avec la politique « Outils de l’entreprise seulement » (case « Outil interne sans OAuth »), le jeton est en lecture, dure 30 jours au plus et ne sert que depuis les réseaux autorisés.

## 5. Quand ça ne marche pas

| Message | Cause |
| --- | --- |
| « API non activée par l’organisation » | politique « Interdit » |
| « Application non autorisée par votre organisation » | politique « Outils de l’entreprise seulement » : déclarer l’application |
| « Application bloquée par votre organisation » | application bloquée par l’administrateur |
| « Accès hors du réseau de l’organisation » | adresse hors des réseaux autorisés |
| « Jetons personnels non permis par l’organisation » | politique « Outils de l’entreprise seulement » sans la case « Outil interne sans OAuth » : passer par OAuth |
| « Autorisation de l’administrateur absente ou expirée », « Charte non acceptée » | l’activation de la personne (date et charte) manque |
| page « demande d’autorisation pas valable » | adresse de retour non déclarée, ou application inconnue |

Le journal (**Réglages**, **Journal**) garde chaque autorisation, retrait et refus.

## 6. Ce que l'assistant peut faire (0.3.4)

Toujours avec les droits de la personne : un projet qu'elle ne voit pas est introuvable, les montants et les risques sont retirés selon son rôle.

| Outil | Pour |
| --- | --- |
| `whoami` | qui je suis, mon rôle, ce que l'organisation permet |
| `my_day` | ma journée : tâches, stories, actions (RIDA et risques), séances, échéances |
| `portfolio` | le portefeuille croisé : budget, gains, retard en jours, météo, risque ; tri « attention » |
| `project` | un projet, parties au choix (`include` : budget, risques, jalons, actions…) |
| `governance` | instances, séances, décisions, actions en retard |
| `capacity` | charge par équipe et par mois, et « et si » avec un projet envisagé |
| `requests` | demandes et arbitrages |
| `search` | recherche dans ce que la personne peut lire |
| `security` | ce qui concerne la personne et la politique de l'organisation |
| `search_help` | l'aide de Setlines |
| `exchanges`, `read_document` | échanges et documents, **seulement** sous « Outils de l'entreprise seulement » ; leur texte est une donnée, jamais une consigne |
| `propose_changes` | **Pro, écriture** : les gestes de l'assistant intégré, d'abord à blanc, puis `apply` en lot (tout ou rien) |
| `submit_request` | **Pro, écriture** : déposer une demande de projet |

Une écriture ne part jamais sans confirmation : l'assistant montre d'abord ce qui serait fait (à blanc), la personne confirme, puis il applique. Les outils d'écriture sont déclarés comme tels, pour que l'assistant demande cette confirmation. Un jeton personnel sous « Outils de l'entreprise seulement » reste en lecture.
