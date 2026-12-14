"""Documents de démonstration (retour du 12 novembre) : quelques pièces jointes légères dans les
échanges du jeu de démonstration, pour montrer qu'un projet porte ses documents (cahier des charges,
expression de besoin, photo de chantier, ordre de mission, maquette, cahier de recette, PV
de réception). Fichiers fabriqués ici, de quelques kilo-octets, sans rien lire au dehors.
"""

from __future__ import annotations

import struct
import zlib


def _pdf_text(text: str) -> str:
    out = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return out.encode("cp1252", "replace").decode("latin-1")


def pdf(title: str, lines: list[str]) -> bytes:
    """Un PDF d'une page : un titre et quelques lignes (Helvetica, encodage WinAnsi)."""
    body = ["BT", "/F1 18 Tf", "56 780 Td", f"({_pdf_text(title)}) Tj", "/F1 11 Tf", "0 -30 Td"]
    for line in lines:
        body += [f"({_pdf_text(line)}) Tj", "0 -18 Td"]
    body.append("ET")
    stream = "\n".join(body).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    return _pdf_file(objects)


def _pdf_file(objects: list[bytes]) -> bytes:
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def pdf_links(
    title: str, intro: list[str], groups: list[tuple[str | None, list[tuple[str, str, str]]]]
) -> bytes:
    """Un PDF d'une page dont chaque entrée est un lien cliquable : (libellé, adresse, note),
    rangées sous un intertitre facultatif. Le texte passe à la ligne tout seul."""
    import textwrap

    y = 786.0
    ops = ["BT", "/F1 17 Tf", "0 g", f"1 0 0 1 56 {y:.0f} Tm", f"({_pdf_text(title)}) Tj"]
    links: list[tuple[float, float, float, float, str]] = []

    def line(text: str, size: int, color: str, gap: int) -> None:
        nonlocal y
        y -= gap
        ops.extend([f"/F1 {size} Tf", color, f"1 0 0 1 56 {y:.0f} Tm", f"({_pdf_text(text)}) Tj"])

    y -= 8
    for text in intro:
        for part in textwrap.wrap(text, 100):
            line(part, 10, "0 g", 14)
    for heading, items in groups:
        if heading:
            y -= 8
            line(heading, 12, "0 g", 16)
        for label, url, note in items:
            y -= 5
            for part in textwrap.wrap(label, 92):
                line(part, 10, "0 0 0.55 rg", 13)
                links.append((56, y - 3, min(539.0, 56 + 5.4 * len(part)), y + 9, url))
            for part in textwrap.wrap(note, 108):
                line(part, 9, "0.3 g", 12)
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    annots = " ".join(f"{6 + i} 0 R" for i in range(len(links)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R "
            f"/Annots [{annots}] >>"
        ).encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    for x1, y1, x2, y2, url in links:
        objects.append(
            (
                f"<< /Type /Annot /Subtype /Link /Rect [{x1:.0f} {y1:.0f} {x2:.0f} {y2:.0f}] "
                f"/Border [0 0 0] /A << /S /URI /URI ({_pdf_text(url)}) >> >>"
            ).encode("latin-1")
        )
    return _pdf_file(objects)


def png(width: int, height: int, blocks: list[tuple[int, int, int, int, tuple[int, int, int]]],
        background: tuple[int, int, int] = (245, 246, 248)) -> bytes:  # fmt: skip
    """Une image PNG faite de rectangles (x, y, largeur, hauteur, couleur) : maquette, plan."""
    rows = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            color = background
            for bx, by, bw, bh, c in blocks:
                if bx <= x < bx + bw and by <= y < by + bh:
                    color = c
            row += bytes(color)
        rows.append(bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


INK = (31, 41, 55)
ACCENT = (26, 92, 140)
SOFT = (210, 222, 234)
LINE = (200, 204, 210)
ROOF = (120, 84, 60)
SKY = (196, 220, 238)


def homepage_mockup() -> bytes:
    """Maquette d'une page d'accueil : bandeau, recherche, trois tuiles, pied."""
    return png(
        240,
        160,
        [
            (0, 0, 240, 22, ACCENT),
            (20, 34, 200, 14, (255, 255, 255)),
            (20, 34, 200, 1, LINE),
            (20, 60, 60, 60, SOFT),
            (90, 60, 60, 60, SOFT),
            (160, 60, 60, 60, SOFT),
            (0, 140, 240, 20, INK),
        ],
    )


def site_photo() -> bytes:
    """« Photo » de chantier stylisée : ciel, bâtiment, toiture en reprise, échafaudage."""
    return png(
        240,
        160,
        [
            (0, 0, 240, 100, SKY),
            (30, 70, 180, 80, (214, 206, 190)),
            (20, 56, 200, 16, ROOF),
            (120, 56, 60, 16, (90, 90, 96)),
            (24, 72, 4, 80, (160, 160, 160)),
            (212, 72, 4, 80, (160, 160, 160)),
            (24, 100, 192, 3, (160, 160, 160)),
            (0, 150, 240, 10, (150, 140, 120)),
        ],
    )


#: (cible, titre de la cible, nom du fichier, auteur, fabrique)
def documents() -> list[tuple[str, str, str, str, bytes]]:
    return [
        (
            "project",
            "Messagerie et agendas",
            "Cahier des charges - messagerie et collaboration.pdf",
            "Julie Bernard",
            pdf(
                "Cahier des charges - Messagerie et agendas",
                [
                    "1. Contexte : 420 boîtes aux lettres, contrat Microsoft 365 à échéance.",
                    "2. Périmètre : messagerie, agendas, carnets d'adresses, accès mobile.",
                    "3. Exigences : hébergement en France, logiciel libre ou européen, RGPD.",
                    "4. Calendrier : pilote de 40 agents, puis généralisation en trois vagues.",
                    "5. Critères de choix : prix 40 %, valeur technique 60 %.",
                ],
            ),
        ),
        (
            "project",
            "Messagerie et agendas",
            "Cahier de recette - pilote.csv",
            "Thomas Roux",
            (
                "Scénario;Attendu;Résultat;Testeur\n"
                "Envoi d'un courriel externe;Reçu en moins d'une minute;Conforme;Thomas Roux\n"
                "Agenda partagé du cabinet;Visible des assistantes;Conforme;Julie Bernard\n"
                "Accès depuis un mobile;Authentification à deux facteurs;Réserve;Thomas Roux\n"
                "Partage d'un dossier;Droits en lecture seule respectés;Conforme;Julie Bernard\n"
            ).encode("utf-8-sig"),
        ),
        (
            "project",
            "Toiture du gymnase",
            "Suivi de chantier - toiture côté nord.png",
            "Marc Lefèvre",
            site_photo(),
        ),
        (
            "project",
            "Toiture du gymnase",
            "Ordre de mission - bureau de contrôle.pdf",
            "Marc Lefèvre",
            pdf(
                "Ordre de mission",
                [
                    "Objet : contrôle technique de la reprise d'étanchéité du gymnase.",
                    "Titulaire : bureau de contrôle, marché à bons de commande n° 2026-14.",
                    "Mission : solidité (L), sécurité des personnes (SEI), avis sur plans.",
                    "Démarrage : à réception du présent ordre. Durée : quatre mois.",
                ],
            ),
        ),
        (
            "project",
            "Toiture du gymnase",
            "PV de réception - lot couverture (modèle).pdf",
            "Marc Lefèvre",
            pdf(
                "Procès-verbal de réception - lot couverture",
                [
                    "Ouvrage : toiture du gymnase, lot couverture et étanchéité.",
                    "Réception prononcée avec réserves : 2 réserves mineures.",
                    "Réserve 1 : relevé d'étanchéité à reprendre en angle nord-est.",
                    "Réserve 2 : descente d'eau pluviale à refixer.",
                    "Levée des réserves attendue sous 30 jours.",
                ],
            ),
        ),
        (
            "project",
            "Portail citoyen",
            "Maquette - page d'accueil.png",
            "Léa Fabre",
            homepage_mockup(),
        ),
        (
            "request",
            "",
            "Expression de besoin.pdf",
            "",
            pdf(
                "Expression de besoin",
                [
                    "Problème : la demande est traitée aujourd'hui par courriel et tableur.",
                    "Utilisateurs : agents d'accueil, familles, service concerné.",
                    "Résultat attendu : un suivi en ligne et moins de ressaisies.",
                    "Contraintes : accessibilité (RGAA), données hébergées en France.",
                ],
            ),
        ),
    ] + autonomy_documents()


# --- Programme « Autonomie numérique » (#389) : références publiques et documents du programme ---

#: Sources publiques de l'étude `docs/etudes/programme-sortie-microsoft.md`, relues le
#: 15 novembre 2026 : (titre, éditeur, date, adresse, ce que la source établit). Le jeu ne copie
#: aucun document d'un tiers : il en donne le lien.
REFERENCES = {
    "gendarmerie": (
        "Le poste de travail du gendarme sous GNU/Linux Ubuntu",
        "LinuxFr",
        "30 janvier 2008",
        "https://linuxfr.org/2008/01/30/23626.html",
        "La gendarmerie annonce le passage de ses postes à Ubuntu, après OpenOffice en 2005.",
    ),
    "gendarmerie-2018": (
        "Le poste de travail en Gendarmerie (passage de plus de 70 000 postes sous Linux)",
        "BlueHats, communauté du logiciel libre de l'État",
        "6 décembre 2018",
        "https://speakerdeck.com/bluehats/"
        "le-poste-de-travail-en-gendarmerie-passage-de-plus-70-000-postes-sous-linux",
        "Présentation du passage de plus de 70 000 postes de la gendarmerie sous Linux.",
    ),
    "cour-des-comptes": (
        "Logiciels et applications utilisés par l'État : les recommandations de la Cour des "
        "comptes",
        "Vie publique",
        "28 octobre 2026",
        "https://www.vie-publique.fr/en-bref/"
        "305121-logiciels-et-applications-utilises-par-letat-quelle-strategie",
        "Rapport du 22 octobre 2026 : 100 M€ de bureautique en 2025 pour l'État, dont 61 M€ de "
        "licences ; 30 à 65 M€ d'économies possibles par an avec le logiciel libre.",
    ),
    "senat": (
        "Commission d'enquête sur la commande publique : audition de Microsoft France",
        "Sénat",
        "10 juin 2025",
        "https://www.senat.fr/compte-rendu-commissions/20250609/ce_commande_publique.html",
        "Sous serment, l'éditeur ne peut pas garantir qu'aucune donnée ne sera transmise aux "
        "autorités américaines sans l'accord des autorités françaises.",
    ),
    "loi": (
        "Loi n° 2024-449 du 21 mai 2024, article 31",
        "Légifrance",
        "21 mai 2024",
        "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049563368",
        "Les données sensibles de l'État hébergées chez un prestataire privé sont protégées "
        "contre tout accès d'autorités d'États tiers.",
    ),
    "decret": (
        "Décret n° 2026-272 du 14 avril 2026",
        "Légifrance",
        "14 avril 2026",
        "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000053900789",
        "Décret d'application de l'article 31 de la loi du 21 mai 2024.",
    ),
    "plan-etat": (
        "Souveraineté numérique : réduction des dépendances extra-européennes",
        "Direction des achats de l'État",
        "16 avril 2026",
        "https://www.economie.gouv.fr/dae/souverainete-numerique-une-dynamique-collective-"
        "pour-accelerer-la-reduction-des-dependances-extra-europeennes",
        "Séminaire interministériel du 8 avril 2026 : chaque ministère prépare un plan de "
        "réduction de ses dépendances.",
    ),
    "etat-linux": (
        "France's digital directorate dumping Windows desktops, adopting Linux instead",
        "The Register",
        "13 avril 2026",
        "https://www.theregister.com/2026/04/13/france_tech_sovereignty_plan/",
        "La direction du numérique de l'État annonce le passage de ses postes à Linux.",
    ),
    "schleswig": (
        "LibreOffice ersetzt Microsoft",
        "Gouvernement du Schleswig-Holstein",
        "4 décembre 2025",
        "https://www.schleswig-holstein.de/DE/landesregierung/ministerien-behoerden/I/Presse/"
        "PI/2025/cds/251204_cds_open-source",
        "Près de 80 % des postes du Land sous LibreOffice et près de 44 000 boîtes migrées ; le "
        "Land annonce plus de 15 M€ de licences économisés.",
    ),
    "sommet": (
        "Sommet sur la souveraineté numérique européenne",
        "Élysée",
        "18 novembre 2025",
        "https://www.elysee.fr/emmanuel-macron/2025/11/18/sommet-sur-la-souverainete-numerique-"
        "europeenne-des-engagements-emblematiques-pour-une-europe-plus-competitive-et-souveraine",
        "France et Allemagne s'engagent à étendre le logiciel libre dans leurs administrations.",
    ),
    "data-act": (
        "Règlement (UE) 2023/2854, article 29",
        "Journal officiel de l'Union européenne",
        "22 décembre 2023",
        "https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=OJ:L_202302854",
        "À compter du 12 janvier 2027, un fournisseur de cloud ne peut plus facturer de frais de "
        "changement de fournisseur.",
    ),
    "panne": (
        "Massive Microsoft 365 outage disrupts Outlook, Teams, Copilot worldwide",
        "BleepingComputer",
        "12 novembre 2026",
        "https://www.bleepingcomputer.com/news/microsoft/"
        "massive-microsoft-365-outage-disrupts-outlook-teams-copilot-worldwide/",
        "Panne mondiale du 12 novembre 2026 ; l'éditeur l'attribue à une mise à niveau de son "
        "réseau et écarte une cyberattaque.",
    ),
    "cnrs": (
        "Le CNRS troque Microsoft Exchange et Zoom contre des outils souverains",
        "Solutions numériques",
        "23 juillet 2026",
        "https://www.solutions-numeriques.com/"
        "le-cnrs-troque-microsoft-exchange-et-zoom-contre-des-outils-souverains/",
        "Retour d'expérience : des économies annoncées, mais une période de stabilisation "
        "difficile ; 2 000 espaces SharePoint à remplacer.",
    ),
    "visio": (
        "L'État généralise Visio dans tous ses services",
        "Le Monde Informatique",
        "26 janvier 2026",
        "https://www.lemondeinformatique.fr/actualites/"
        "lire-l-etat-generalise-visio-dans-tous-ses-services-99155.html",
        "L'outil de visioconférence de l'État doit être généralisé d'ici 2027.",
    ),
    "la-suite": (
        "La Suite numérique",
        "Direction interministérielle du numérique",
        "consultée le 15 novembre 2026",
        "https://lasuite.numerique.gouv.fr/",
        "Des outils libres que toute organisation peut déployer pour elle-même.",
    ),
    "euro-office": (
        "Euro-Office: First version of the open-source web office is here",
        "heise",
        "9 juin 2026",
        "https://www.heise.de/en/news/"
        "Euro-Office-First-version-of-the-open-source-web-office-is-here-11322160.html",
        "Suite bureautique en ligne libre, portée par des acteurs européens ; première version "
        "stable le 9 juin 2026.",
    ),
    "pilote-danois": (
        "Sortir de Microsoft : ce que le pilote danois aurait dû nous apprendre",
        "Journal du Net",
        "5 novembre 2026",
        "https://www.journaldunet.com/solutions/dsi/"
        "1557317-sortir-de-microsoft-ce-que-le-pilote-danois-aurait-du-nous-apprendre/",
        "Un pilote arrêté sans bilan : mise en forme et suivi des modifications en cause.",
    ),
    "sharepoint": (
        "Another massive security snafu hits Microsoft",
        "The Register",
        "21 juillet 2025",
        "https://www.theregister.com/2025/07/21/massive_security_snafu_microsoft/",
        "Faille critique exploitée sur les SharePoint installés sur site.",
    ),
    "anssi": (
        "Prestataires de services d'informatique en nuage (SecNumCloud)",
        "ANSSI",
        "consultée le 15 novembre 2026",
        "https://cyber.gouv.fr/offre-de-service/solutions-certifiees-et-qualifiees/"
        "services-de-securite-evalue/solutions-en-cours-de-qualification/prestataires-secnumcloud/",
        "Liste officielle des offres qualifiées ou en cours de qualification.",
    ),
    "cloud-qualifie": (
        "SecNumCloud : avec OVHcloud, NumSpot rejoint le cercle restreint des clouds qualifiés",
        "Solutions numériques",
        "2 septembre 2026",
        "https://www.solutions-numeriques.com/"
        "secnumcloud-avec-ovhcloud-numspot-rejoint-le-cercle-restreint-des-clouds-qualifies/",
        "Deux offres françaises de plus qualifiées le 1er septembre 2026.",
    ),
    "strategie": (
        "Souveraineté numérique : la Cour des comptes dénonce l'absence de stratégie",
        "Banque des Territoires",
        "3 novembre 2025",
        "https://www.banquedesterritoires.fr/"
        "souverainete-numerique-la-cour-des-comptes-denonce-labsence-de-strategie",
        "Un surcoût de 25 à 40 % pour un hébergement qualifié est jugé acceptable.",
    ),
    "munich": (
        "Munich Approves €49.3m Windows 10 Migration Plan",
        "Silicon UK",
        "24 novembre 2017",
        "https://www.silicon.co.uk/workspace/munich-approves-49-3-windows-10-migration-225263",
        "Contre-exemple : la ville revient à Windows après avoir choisi Linux.",
    ),
    "menace": (
        "Panorama de la cybermenace 2025",
        "ANSSI",
        "11 mars 2026",
        "https://cert.cyber.gouv.fr/cti/CERTFR-2026-CTI-002/",
        "Les équipements exposés sur Internet sont la première porte d'entrée des attaques.",
    ),
}

#: Sites des produits cités dans le programme
PRODUCTS = {
    "LemonLDAP::NG": "https://lemonldap-ng.org/",
    "BlueMind": "https://www.bluemind.net/",
    "Nextcloud": "https://nextcloud.com/pricing/",
    "LibreOffice": "https://www.libreoffice.org/",
    "Euro-Office": "https://github.com/Euro-Office",
    "Visio (La Suite numérique)": "https://lasuite.numerique.gouv.fr/",
    "XWiki": "https://www.xwiki.org/",
    "Proxmox VE": "https://www.proxmox.com/en/products/proxmox-virtual-environment/overview",
    "Ubuntu": "https://ubuntu.com/desktop",
}

#: Projet : (références, produits)
REFERENCES_OF = {
    "Autonomie numérique": (
        (
            "cour-des-comptes",
            "senat",
            "loi",
            "decret",
            "plan-etat",
            "schleswig",
            "sommet",
            "data-act",
        ),
        (),
    ),
    "Messagerie et agendas": (("panne", "schleswig", "cnrs"), ("BlueMind",)),
    "Connexion unique et annuaire": (("menace",), ("LemonLDAP::NG",)),
    "Visioconférence": (("visio", "la-suite"), ("Visio (La Suite numérique)",)),
    "Fichiers partagés et messagerie instantanée": (("la-suite",), ("Nextcloud",)),
    "Suite bureautique": (
        ("schleswig", "euro-office", "pilote-danois"),
        ("LibreOffice", "Euro-Office"),
    ),
    "Espaces SharePoint et extranets": (("sharepoint", "cnrs"), ("Nextcloud", "XWiki")),
    "Hébergement hors cloud Microsoft": (
        ("anssi", "cloud-qualifie", "strategie", "data-act"),
        ("Proxmox VE",),
    ),
    "Poste de travail Linux": (
        ("gendarmerie", "gendarmerie-2018", "etat-linux", "munich"),
        ("Ubuntu",),
    ),
}


def references_pdf(project: str) -> bytes:
    """Les références publiques d'un projet : une page, chaque source est un lien cliquable,
    avec son éditeur, sa date et ce qu'elle établit."""
    keys, products = REFERENCES_OF[project]
    sources = []
    for key in keys:
        title, publisher, day, url, summary = REFERENCES[key]
        sources.append((title, url, f"{publisher}, {day}. {summary}"))
    groups: list[tuple[str | None, list[tuple[str, str, str]]]] = [(None, sources)]
    if products:
        groups.append(("Produits cités", [(name, PRODUCTS[name], "") for name in products]))
    return pdf_links(
        f"Références publiques : {project}",
        [
            "Sources publiques relues le 15 novembre 2026 : un clic sur un titre ouvre la source. "
            "Les chiffres du projet, eux, sont ceux de la démonstration.",
        ],
        groups,
    )


def autonomy_documents() -> list[tuple[str, str, str, str, bytes]]:
    """Documents du programme « Autonomie numérique » : mêmes colonnes que `documents`."""
    out = [
        (
            "project",
            "Autonomie numérique",
            "Note de cadrage - Autonomie numérique.pdf",
            "Sophie Garnier",
            pdf(
                "Note de cadrage - programme Autonomie numérique",
                [
                    "1. Objectif : sortir en quatre ans des produits et du cloud Microsoft.",
                    "2. Périmètre : identités, messagerie, fichiers, visioconférence, bureautique,",
                    "   espaces SharePoint, hébergement, postes de travail. Hors périmètre : les",
                    "   logiciels métier ; 35 postes Windows sont gardés pour eux.",
                    "3. Huit projets, dans cet ordre : les identités, les outils, puis les postes.",
                    "4. Budget : 500 k€ d'investissement sur quatre exercices.",
                    "5. Fonctionnement : 168 k€ par an aujourd'hui, 99 k€ à terme (-41 %).",
                    "6. Retour sur investissement : huit à neuf ans à prix constants.",
                    "7. Gouvernance : comité de pilotage trimestriel, présidé par la directrice",
                    "   générale des services ; un référent par service.",
                    "8. Risques : périmètre des espaces SharePoint, macros, logiciels métier.",
                ],
            ),
        ),
        (
            "project",
            "Autonomie numérique",
            "Délibération - programme Autonomie numérique.pdf",
            "Hélène Vidal",
            pdf(
                "Délibération du conseil municipal (projet)",
                [
                    "Objet : programme Autonomie numérique.",
                    "Le conseil municipal, après en avoir délibéré :",
                    "- approuve le programme et ses huit projets ;",
                    "- ouvre une autorisation de programme de 500 000 euros sur quatre exercices ;",
                    "- crédits de paiement : 195 000, 160 000, 110 000 et 35 000 euros ;",
                    "- demande un point d'avancement au conseil une fois par an.",
                    "Document de démonstration : commune et montants fictifs.",
                ],
            ),
        ),
        (
            "project",
            "Espaces SharePoint et extranets",
            "Inventaire des espaces SharePoint.csv",
            "Aurélie Martin",
            (
                "Direction;Espaces;Actifs depuis deux ans;Automatisations;Comptes externes\n"
                "Direction générale;18;14;6;0\n"
                "Systèmes d'information;22;17;9;0\n"
                "Services techniques;41;25;11;12\n"
                "Éducation, jeunesse, restauration;56;31;8;88\n"
                "Ressources humaines et finances;37;22;12;0\n"
                "Culture, sports et associations;38;13;0;40\n"
                "Total;212;122;46;140\n"
            ).encode("utf-8-sig"),
        ),
        (
            "project",
            "Poste de travail Linux",
            "Inventaire des applications.csv",
            "Aurélie Martin",
            (
                "Famille;Applications;Dans le navigateur;Sous Linux;Sous Windows seulement\n"
                "Finances et ressources humaines;9;4;1;4\n"
                "État civil, élections, cimetières;7;3;0;4\n"
                "Urbanisme et services techniques;11;5;3;3\n"
                "Écoles, restauration, jeunesse;8;7;0;1\n"
                "Bureautique et collaboration;12;8;4;0\n"
                "Outils de la DSI;14;6;6;2\n"
                "Total;61;33;14;14\n"
            ).encode("utf-8-sig"),
        ),
    ]
    authors = {"Autonomie numérique": "Sophie Garnier", "Messagerie et agendas": "Julie Bernard"}
    for project in REFERENCES_OF:
        out.append(
            (
                "project",
                project,
                f"Références publiques - {project}.pdf",
                authors.get(project, "Aurélie Martin"),
                references_pdf(project),
            )
        )
    return out
