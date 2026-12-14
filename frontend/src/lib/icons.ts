/**
 * Icônes des projets, thèmes et directions (lot CH) : un choix de Tabler Icons (licence MIT),
 * au trait, avec des mots-clés en français pour la recherche. Seules ces icônes entrent dans
 * l'application, pour garder un poids de page raisonnable. Une icône est facultative et se place
 * avant le nom ; elle ne remplace jamais la météo ni les pastilles d'état.
 */
import { IconAccessible, IconAnchor, IconBabyCarriage, IconBallFootball, IconBike, IconBolt, IconBooks, IconBriefcase, IconBuilding, IconBuildingBank, IconBuildingCastle, IconBuildingChurch, IconBuildingCommunity, IconBuildingHospital, IconBulb, IconBus, IconCalendar, IconCamera, IconCertificate, IconChartLine, IconChecklist, IconClipboardCheck, IconCloud, IconCode, IconCoinEuro, IconDatabase, IconDeviceDesktop, IconDeviceMobile, IconDroplet, IconFileText, IconFish, IconFlag, IconFlame, IconGavel, IconHammer, IconHeadset, IconHeartHandshake, IconHome, IconIdBadge2, IconLeaf, IconLock, IconMail, IconMapPin, IconMessage, IconMicroscope, IconMusic, IconNetwork, IconOld, IconPaint, IconPalette, IconParking, IconPhone, IconPlant2, IconPlug, IconPrinter, IconReceipt, IconRecycle, IconRoad, IconRocket, IconScale, IconSchool, IconServer, IconSettings, IconShield, IconShieldLock, IconShoppingCart, IconStar, IconStethoscope, IconSun, IconSwimming, IconTarget, IconTheater, IconTicket, IconTool, IconTractor, IconTrafficLights, IconTrees, IconTrophy, IconTruck, IconUserCheck, IconUsers, IconWifi, IconWind, IconWorld, IconWorldWww, type Icon } from '@tabler/icons-react'
import { tr } from './i18n'

export const ICONS: [string, Icon, string][] = [
  ['building-community', IconBuildingCommunity, tr('Mairie, collectivité, commune, hôtel de ville')],
  ['building', IconBuilding, tr('Bâtiment, immeuble, siège, locaux')],
  ['building-bank', IconBuildingBank, tr('Finances, banque, trésorerie')],
  ['building-hospital', IconBuildingHospital, tr('Santé, hôpital, soins')],
  ['building-church', IconBuildingChurch, tr('Patrimoine, culte, église')],
  ['building-castle', IconBuildingCastle, tr('Patrimoine, monument, château, tourisme')],
  ['school', IconSchool, tr('École, éducation, enseignement, scolaire')],
  ['books', IconBooks, tr('Bibliothèque, médiathèque, lecture, culture')],
  ['theater', IconTheater, tr('Culture, spectacle, théâtre')],
  ['music', IconMusic, tr('Musique, conservatoire, concert')],
  ['palette', IconPalette, tr('Arts, création, design, communication')],
  ['ball-football', IconBallFootball, tr('Sport, stade, football')],
  ['swimming', IconSwimming, tr('Piscine, natation, sport')],
  ['bike', IconBike, tr('Vélo, mobilité douce, cyclable')],
  ['bus', IconBus, tr('Transport, bus, mobilité')],
  ['road', IconRoad, tr('Route, voirie, travaux')],
  ['traffic-lights', IconTrafficLights, tr('Circulation, signalisation, voirie')],
  ['parking', IconParking, tr('Stationnement, parking')],
  ['truck', IconTruck, tr('Logistique, livraison, flotte, véhicules')],
  ['droplet', IconDroplet, tr('Eau, assainissement, réseau d’eau')],
  ['bolt', IconBolt, tr('Énergie, électricité')],
  ['sun', IconSun, tr('Solaire, énergie renouvelable')],
  ['wind', IconWind, tr('Éolien, air, qualité de l’air')],
  ['flame', IconFlame, tr('Chauffage, gaz, incendie')],
  ['leaf', IconLeaf, tr('Environnement, écologie, transition')],
  ['trees', IconTrees, tr('Espaces verts, forêt, parc')],
  ['plant-2', IconPlant2, tr('Agriculture, jardin, végétalisation')],
  ['recycle', IconRecycle, tr('Déchets, recyclage, économie circulaire')],
  ['tractor', IconTractor, tr('Agriculture, rural')],
  ['fish', IconFish, tr('Pêche, milieu aquatique')],
  ['anchor', IconAnchor, tr('Port, maritime')],
  ['home', IconHome, tr('Logement, habitat')],
  ['users', IconUsers, tr('Population, usagers, équipe, ressources humaines')],
  ['user-check', IconUserCheck, tr('Recrutement, accueil, ressources humaines')],
  ['old', IconOld, tr('Seniors, personnes âgées, autonomie')],
  ['baby-carriage', IconBabyCarriage, tr('Petite enfance, crèche, famille')],
  ['heart-handshake', IconHeartHandshake, tr('Social, solidarité, action sociale')],
  ['accessible', IconAccessible, tr('Accessibilité, handicap, inclusion')],
  ['stethoscope', IconStethoscope, tr('Santé, médical, prévention')],
  ['shield', IconShield, tr('Sécurité, protection, prévention')],
  ['shield-lock', IconShieldLock, tr('Cybersécurité, sécurité informatique, conformité')],
  ['lock', IconLock, tr('Confidentialité, accès, droits')],
  ['scale', IconScale, tr('Juridique, droit, conformité, justice')],
  ['gavel', IconGavel, tr('Marchés publics, juridique, contentieux')],
  ['certificate', IconCertificate, tr('Certification, qualité, label')],
  ['clipboard-check', IconClipboardCheck, tr('Audit, contrôle, inspection, qualité')],
  ['checklist', IconChecklist, tr('Procédures, plan d’action, conformité')],
  ['server', IconServer, tr('Serveurs, infrastructure, hébergement')],
  ['database', IconDatabase, tr('Données, base de données, entrepôt')],
  ['cloud', IconCloud, tr('Cloud, hébergement, SaaS')],
  ['network', IconNetwork, tr('Réseau, télécoms, interconnexion')],
  ['wifi', IconWifi, tr('Wi-Fi, sans-fil, connectivité')],
  ['device-desktop', IconDeviceDesktop, tr('Postes de travail, informatique, matériel')],
  ['device-mobile', IconDeviceMobile, tr('Mobile, application, téléphone')],
  ['printer', IconPrinter, tr('Impression, reprographie')],
  ['headset', IconHeadset, tr('Support, assistance, centre d’appels')],
  ['phone', IconPhone, tr('Téléphonie, standard')],
  ['mail', IconMail, tr('Messagerie, courriel, courrier')],
  ['message', IconMessage, tr('Communication, échanges, relation usagers')],
  ['world-www', IconWorldWww, tr('Site internet, portail, numérique')],
  ['world', IconWorld, tr('International, ouverture, global')],
  ['code', IconCode, tr('Développement, logiciel, application')],
  ['plug', IconPlug, tr('Intégration, interface, raccordement')],
  ['settings', IconSettings, tr('Paramétrage, maintenance, exploitation')],
  ['tool', IconTool, tr('Maintenance, travaux, outillage')],
  ['hammer', IconHammer, tr('Travaux, construction, rénovation')],
  ['paint', IconPaint, tr('Rénovation, peinture, aménagement')],
  ['file-text', IconFileText, tr('Documents, dématérialisation, GED')],
  ['receipt', IconReceipt, tr('Facturation, comptabilité')],
  ['coin-euro', IconCoinEuro, tr('Budget, finances, investissement')],
  ['chart-line', IconChartLine, tr('Pilotage, indicateurs, performance')],
  ['target', IconTarget, tr('Objectifs, stratégie, priorités')],
  ['rocket', IconRocket, tr('Lancement, innovation, transformation')],
  ['bulb', IconBulb, tr('Idées, innovation, participation')],
  ['calendar', IconCalendar, tr('Événement, planning, agenda')],
  ['ticket', IconTicket, tr('Billetterie, réservation')],
  ['shopping-cart', IconShoppingCart, tr('Achats, commerce, approvisionnement')],
  ['briefcase', IconBriefcase, tr('Économie, entreprises, emploi')],
  ['microscope', IconMicroscope, tr('Recherche, laboratoire, science')],
  ['camera', IconCamera, tr('Vidéoprotection, image, photographie')],
  ['map-pin', IconMapPin, tr('Territoire, site, localisation')],
  ['flag', IconFlag, tr('Projet phare, jalon, priorité')],
  ['star', IconStar, tr('Excellence, favori, mise en avant')],
  ['trophy', IconTrophy, tr('Réussite, concours, sport')],
  ['id-badge-2', IconIdBadge2, tr('Identité, badge, accès')],
]

const BY_NAME = new Map(ICONS.map(([n, C]) => [n, C]))

export const iconOf = (name: string | null | undefined): Icon | null => (name ? BY_NAME.get(name) ?? null : null)

const fold = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Icônes dont les mots-clés (ou le nom) contiennent chaque mot cherché, accents ignorés. */
export function searchIcons(query: string): [string, Icon, string][] {
  const words = fold(query).split(/\s+/).filter(Boolean)
  if (!words.length) return ICONS
  return ICONS.filter(([n, , k]) => {
    const hay = fold(`${n} ${k}`)
    return words.every((w) => hay.includes(w))
  })
}
