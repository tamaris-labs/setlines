# ruff: noqa: E501
"""Textes développés des deux petites démonstrations (0.2.6) : l'Atelier Morel (artisan du
bâtiment) et le Service numérique (petite équipe informatique). Organisations fictives. Ni chiffre,
ni date, ni montant nouveau : voir `seed_enrich`."""

from demo.seed_enrich import (
    ANSSI,
    ARTISANAT,
    CYBERMAL,
    MOTS_DE_PASSE,
    NIS2_EU,
    QUALIBAT,
    SAUVEGARDES,
    SERVICE_PUBLIC,
    Entry,
)

WORKSHOP_PROJECTS: dict[str, Entry] = {
    "Rénovation de la boutique Lemaire": (
        "Rénover la boutique Lemaire : cloisons, électricité, sols et agencement, sans fermer plus que nécessaire.",
        "Un commerçant veut rouvrir avec une boutique remise à neuf ; le chantier se déroule dans un local en activité réduite et dépend de plusieurs corps de métier.",
        "Tenir la date de réouverture, coordonner les artisans qui interviennent après l'Atelier et garder le client informé de chaque étape.",
        "Une boutique prête à temps, un devis respecté et un client qui recommande l'atelier.",
        [QUALIBAT, ARTISANAT],
    ),
    "Cuisine Durand": (
        "Poser la cuisine de la famille Durand : dépose, plomberie, électricité, meubles et plan de travail.",
        "Les clients vivent dans le logement pendant les travaux ; la livraison des meubles et du plan de travail conditionne la fin du chantier.",
        "Planifier les livraisons, protéger les lieux, signaler tôt tout imprévu et respecter le devis signé.",
        "Une cuisine posée proprement, des clients rassurés tout au long du chantier et une réception sans réserve.",
        [QUALIBAT, SERVICE_PUBLIC],
    ),
    "Salle de bains Leroux": (
        "Refaire la salle de bains des Leroux : étanchéité, carrelage, sanitaires et ventilation.",
        "Une salle de bains concentre l'eau, l'électricité et l'humidité ; les défauts d'étanchéité se paient longtemps après la fin du chantier.",
        "Respecter les temps de séchage, contrôler l'étanchéité avant la pose et laisser une trace des travaux réalisés.",
        "Une salle de bains durable, un dossier de fin de travaux et des garanties claires pour les clients.",
        [QUALIBAT, SERVICE_PUBLIC],
    ),
    "Interventions chez les clients": (
        "Suivre les petites interventions et dépannages chez les clients, du premier appel à la facturation.",
        "Entre deux gros chantiers, l'atelier reçoit des demandes courtes et urgentes qui se perdent facilement dans les messages et les carnets.",
        "Ne laisser aucune demande sans réponse, ordonner les interventions selon l'urgence et facturer ce qui a été fait.",
        "Des clients répondus rapidement, un planning plus lisible et moins d'oublis de facturation.",
        [ARTISANAT],
    ),
}

TEAM_PROJECTS: dict[str, Entry] = {
    "Migration de la messagerie": (
        "Migrer la messagerie de la structure vers un service hébergé en France, sans perdre de courriels ni d'agendas.",
        "Le contrat actuel arrive à échéance et la structure souhaite un hébergeur dont elle maîtrise les conditions.",
        "Basculer les boîtes par groupes, reprendre les agendas partagés et prévenir chaque personne avant sa bascule.",
        "Une messagerie fiable, un coût connu à l'avance et moins de dépendance à un fournisseur.",
        [CYBERMAL, ANSSI],
    ),
    "Mise en conformité cybersécurité": (
        "Atteindre un niveau de sécurité raisonnable et documenté, adapté à la taille de la structure.",
        "Les obligations de cybersécurité s'étendent à de nombreuses organisations ; une petite équipe doit choisir ses priorités.",
        "Commencer par les mesures qui réduisent le plus de risque : mots de passe, sauvegardes, mises à jour, sensibilisation.",
        "Moins d'incidents, une trace des mesures prises et des utilisateurs qui savent à qui s'adresser.",
        [NIS2_EU, ANSSI, MOTS_DE_PASSE],
    ),
    "Renouvellement du parc (80 postes)": (
        "Remplacer les postes de travail arrivés en fin de vie, par lots, sans interrompre le travail des équipes.",
        "Des postes anciens ralentissent les utilisateurs et ne reçoivent plus de mises à jour.",
        "Planifier les remplacements au rythme de chaque service, reprendre les données et recycler les anciens postes.",
        "Des postes homogènes, une maintenance simplifiée et des anciens équipements réemployés ou recyclés.",
        [CYBERMAL],
    ),
    "Sauvegardes externalisées": (
        "Sauvegarder les données de la structure hors de ses locaux et vérifier régulièrement qu'on sait les restaurer.",
        "Les sauvegardes sont aujourd'hui sur des disques proches des serveurs : un incendie ou un rançongiciel les atteindrait aussi.",
        "Choisir un hébergeur de confiance, chiffrer les sauvegardes et planifier des tests de restauration.",
        "Des données récupérables après un sinistre et une reprise d'activité plus rapide.",
        [SAUVEGARDES, ANSSI],
    ),
    "Téléphonie IP": (
        "Passer la téléphonie à la voix sur IP, en gardant les numéros connus des usagers.",
        "Les anciennes lignes sont coûteuses et peu souples ; les agents souhaitent être joignables depuis plusieurs lieux.",
        "Garder les numéros, tester la qualité sur le réseau existant et former les utilisateurs aux nouvelles fonctions.",
        "Des appels joignables partout, une facture télécom plus lisible et un standard simplifié.",
        [CYBERMAL],
    ),
    "Wi-Fi des sites": (
        "Couvrir les sites en Wi-Fi sécurisé, avec un réseau pour le personnel et un autre pour les visiteurs.",
        "Les accès actuels sont hétérogènes d'un site à l'autre et ne distinguent pas les visiteurs du personnel.",
        "Séparer les réseaux, gérer les accès par personne et prévoir qui supervise ensuite.",
        "Une connexion fiable pour tous, des réseaux cloisonnés et moins de demandes d'assistance.",
        [ANSSI, CYBERMAL],
    ),
}

TEAM_REQUESTS: dict[str, Entry] = {
    "Écran pour la salle du conseil": (
        None,
        "Les présentations en salle du conseil passent par un adaptateur qui tombe en panne régulièrement.",
        "Choisir un écran et une connexion sans fil simples, sans multiplier les câbles ni les accès au réseau.",
        "Des séances qui commencent à l'heure.",
        [CYBERMAL],
    ),
    "Imprimante couleur au service RH": (
        None,
        "Les affiches de recrutement partent chez un imprimeur, avec des délais et un coût à chaque fois.",
        "Comparer le coût d'une impression interne avec celui de l'externe, et prévoir la maintenance et les consommables.",
        "Des affiches produites plus vite, ajustables au dernier moment.",
        [],
    ),
}
