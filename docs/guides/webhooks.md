# Recevoir les webhooks de Setlines (version Pro, 0.6.1)

Pour l'administration de l'organisation et son service informatique. Un webhook **prévient un de
vos outils** (supervision, entrepôt de données, outil de tickets) qu'un objet a changé, sans qu'il
ait à relire l'API à intervalles. Il faut la licence Pro (fonction « webhooks ») ; sans elle, la
carte n'apparaît pas et les routes répondent « introuvable ».

## 1. Ce qui est envoyé

Cinq familles d'événements, au choix pour chaque webhook :

| Famille   | Type envoyé         | Quand                                              |
|-----------|---------------------|----------------------------------------------------|
| Météo     | `weather.changed`   | la météo d'un projet change                        |
| Jalons    | `milestone.changed` | un jalon est créé, modifié ou retiré               |
| Décisions | `decision.changed`  | une décision est créée, modifiée ou retirée        |
| Demandes  | `request.changed`   | une demande est déposée, modifiée ou retirée       |
| Budget    | `budget.changed`    | une ligne de budget est créée, modifiée ou retirée |

L'avis est **léger** : il ne porte ni contenu, ni nom de personne, seulement de quoi relire l'objet
par l'API, avec les droits du jeton de votre outil (un projet invisible pour lui reste
« introuvable ») :

```json
{
  "id": "5b0c…",
  "type": "weather.changed",
  "object_id": "a1f2…",
  "project_id": "a1f2…",
  "occurred_at": "2026-11-30T09:12:44.120000+00:00"
}
```

En-têtes :

- `Setlines-Delivery` : identifiant de la livraison, le même à chaque reprise : écartez un doublon ;
- `Setlines-Event` : le type ;
- `Setlines-Signature` : `t=<horodatage Unix>,v1=<signature>` ; pendant les 24 heures qui suivent
  un renouvellement du secret, une seconde valeur `v1` est signée avec l'ancien.

La signature est le HMAC-SHA256, en hexadécimal, du texte `<horodatage>.<corps>` (corps brut, tel
que reçu), avec le secret du webhook comme clé.

## 2. Dans Setlines

Réglages › Discussions, canaux et courriel, carte « Webhooks » :

1. Donner un nom, l'adresse de réception (HTTPS, joignable depuis Internet : une adresse du réseau
   interne, de boucle locale ou réservée est refusée) et cocher les événements.
2. Copier le **secret de signature** tout de suite : il ne s'affiche plus. Il est gardé chiffré.
3. « Renouveler le secret » en donne un nouveau ; l'ancien signe encore 24 heures, le temps de le
   saisir dans votre outil.

## 3. Dans votre outil : vérifier la signature

Refusez tout avis dont la signature ne correspond pas, ou dont l'horodatage a plus de cinq
minutes (rejeu). Exemple en Python, rejoué tel quel par les tests de Setlines :

<!-- exemple-verification -->
```python
import hashlib
import hmac
import time


def verify(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    """Vrai si l'en-tête Setlines-Signature correspond au corps reçu et au secret."""
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    stamps = [v for k, v in parts if k == "t"]
    signatures = [v for k, v in parts if k == "v1"]
    if not stamps or not signatures or not stamps[0].isdigit():
        return False
    if abs(time.time() - int(stamps[0])) > tolerance:
        return False
    signed = stamps[0].encode() + b"." + body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)
```
<!-- fin-exemple-verification -->

Répondez par un statut 2xx dans les huit secondes ; le corps de la réponse est ignoré. Aucune
redirection n'est suivie.

## 4. Reprises et arrêt

- Un envoi refusé (statut hors 2xx, délai dépassé, destinataire injoignable) est repris après 1,
  5 et 15 minutes, puis toutes les heures ; la veille de nuit reprend ce qui reste.
- Après **24 heures d'échecs de suite**, le webhook s'arrête : la carte l'affiche, avec la dernière
  erreur, et les envois en attente sont abandonnés. « Relancer » le remet en service pour les
  changements suivants.
- Les livraisons sont gardées 30 jours (sorte, identifiants, date, statut), puis effacées.

## 5. En cas de souci

- « Introuvable » : licence absente ou sans la fonction « webhooks ».
- « Adresse du réseau interne refusée » ou « Adresse réservée refusée » : l'adresse doit être
  publique, en HTTPS.
- « Adresse ou secret illisible » : la clé de chiffrement du serveur a changé sans l'ancienne
  (rotation de la clé, `SETLINE_SECRET_KEY_OLD`) ; retirez et recréez le webhook.
