"""Registre des durées de conservation appliquées par Setlines (`/admin/privacy`), sorti de
`privacy.py` en 0.7.0 pour la taille du fichier."""

from pydantic import BaseModel


class Retention(BaseModel):
    data: str
    duration: str
    basis: str


RETENTION: list[Retention] = [
    Retention(
        data="Projets, plannings, budgets, décisions, échanges et documents",
        duration="Tant que l'organisation les garde ; supprimés avec l'organisation",
        basis="Mission de service public ou intérêt légitime (pilotage des projets)",
    ),
    Retention(
        data="Comptes des personnes",
        duration="Jusqu'à l'effacement par l'administration ou la fin du compte ; comptes "
        "externes (invités, prestataires) effacés après inactivité si l'organisation l'a activé",
        basis="Nécessaire à l'accès à l'outil",
    ),
    Retention(
        data="Temps passés et semaines de temps validées",
        duration="Tant que l'organisation garde le projet ; à l'effacement d'une personne, ses "
        "temps restent, anonymisés, pour que le coût du projet reste juste",
        basis="Mission de service public ou intérêt légitime (suivi des coûts des projets)",
    ),
    Retention(
        data="Suivi des semaines de temps non envoyées et des actions en retard (résumé du lundi)",
        duration="Calculé à chaque passage, jamais stocké ; seul le responsable du projet lit les "
        "noms, sur « Temps à valider » ; ailleurs et dans les messages, des comptes seulement",
        basis="Mission de service public ou intérêt légitime (suivi des temps du projet) ; "
        "l'information du comité social et économique peut être requise",
    ),
    Retention(
        data="Suppléance déclarée sur une absence et arbitrages rendus par un suppléant (Pro)",
        duration="La suppléance disparaît avec l'absence ; « rendu par X pour Y » reste avec "
        "l'arbitrage ; les noms sont remplacés à l'effacement d'une personne",
        basis="Continuité du service (mission de service public ou intérêt légitime)",
    ),
    Retention(
        data="Journal des actions (qui a modifié quoi, et quand)",
        duration="Tant que l'organisation existe ; le nom d'une personne effacée y est remplacé",
        basis="Traçabilité des décisions et sécurité du système d'information",
    ),
    Retention(
        data="Journal des connexions (adresse IP, navigateur)",
        duration="Un an, puis effacé automatiquement",
        basis="Sécurité du système d'information",
    ),
    Retention(
        data="Sessions de connexion",
        duration="30 jours au plus, fermées après 12 heures sans activité ; effacées à expiration",
        basis="Nécessaire à l'accès à l'outil",
    ),
    Retention(
        data="Jetons d'accès à l'API et journal de leur usage (assistants extérieurs)",
        duration="Jeton : 90 jours au plus, révocable ; journal : un an, puis effacé",
        basis="Sécurité du système d'information et traçabilité des accès",
    ),
    Retention(
        data="Livraisons des webhooks (sorte d'événement, identifiants, date ; sans contenu)",
        duration="30 jours, puis effacées par la veille",
        basis="Preuve de remise aux outils de l'organisation",
    ),
    Retention(
        data="Enregistrements audio des séances",
        duration="À la validation du compte rendu, ou après 30 ou 90 jours, selon la séance",
        basis="Préparation du compte rendu",
    ),
    Retention(
        data="Passkeys (nom, dates, clé publique de l'appareil ; jamais de donnée biométrique)",
        duration="Tant que la personne les garde ; effacées avec son compte. Portées par la "
        "personne, pas par une organisation : quitter une organisation ne les retire pas",
        basis="Connexion sans lien et second facteur",
    ),
    Retention(
        data="Questions posées aux assistants IA",
        duration="Non conservées par Setlines (ni historique serveur, ni mémoire) ; le journal "
        "note qu'une question a été posée et les outils utilisés, sans son texte",
        basis="—",
    ),
]
