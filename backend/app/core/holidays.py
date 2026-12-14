"""Jours fériés (E7, 0.1.10) : les onze jours fériés de métropole, retirés des jours ouvrés de la
capacité et de la charge. Module pur, sans base ni réglage.

Le lundi de Pentecôte compte comme férié (journée de solidarité souvent posée ailleurs). Depuis la
0.3.1 (P15), `WorkCalendar` ajoute l'Alsace et la Moselle (Vendredi saint, 26 décembre) et les
jours non travaillés réglés par l'organisation : les fonctions du haut du fichier gardent le
calendrier de métropole seul, celles de `WorkCalendar` suivent celui de l'organisation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache


def easter(year: int) -> date:
    """Dimanche de Pâques (calendrier grégorien, algorithme de Meeus)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    day = (h + m - 7 * n + 114) % 31 + 1
    return date(year, month, day)


@lru_cache(maxsize=64)
def french_holidays(year: int) -> frozenset[date]:
    sunday = easter(year)
    return frozenset(
        {
            date(year, 1, 1),  # Jour de l'an
            sunday + timedelta(days=1),  # Lundi de Pâques
            date(year, 5, 1),  # Fête du travail
            date(year, 5, 8),  # Victoire 1945
            sunday + timedelta(days=39),  # Ascension
            sunday + timedelta(days=50),  # Lundi de Pentecôte
            date(year, 7, 14),  # Fête nationale
            date(year, 8, 15),  # Assomption
            date(year, 11, 1),  # Toussaint
            date(year, 11, 11),  # Armistice
            date(year, 12, 25),  # Noël
        }
    )


def is_holiday(day: date) -> bool:
    return day in french_holidays(day.year)


def is_working_day(day: date) -> bool:
    """Lundi à vendredi, hors jour férié."""
    return day.weekday() < 5 and not is_holiday(day)


def next_working_day[D: date](day: D) -> D:
    """Le jour même s'il est ouvré, sinon le prochain : dates de la démo, qu'aucun rendez-vous ne
    tombe un dimanche ni à Noël (1.0.6, constat 0.9.3). Garde l'heure d'un `datetime`."""
    while not is_working_day(day.date() if isinstance(day, datetime) else day):
        day += timedelta(days=1)
    return day


def count_working_days(start: date, end: date) -> int:
    """Nombre de jours ouvrés de start à end inclus, sans parcourir les jours (0.1.16, #380).

    Même résultat que `len(business_days(start, end))` : semaines entières, jours restants, puis
    les jours fériés tombés en semaine dans l'intervalle. Les vues de portefeuille le demandent
    pour chaque tâche sans charge saisie ; compté jour par jour, il coûtait des dizaines de
    milliers d'appels par écran sur un gros portefeuille.
    """
    n = (end - start).days + 1
    if n <= 0:
        return 0
    weeks, rest = divmod(n, 7)
    first = start.weekday()
    count = weeks * 5 + sum(1 for i in range(rest) if (first + i) % 7 < 5)
    for year in range(start.year, end.year + 1):
        count -= sum(1 for h in french_holidays(year) if start <= h <= end and h.weekday() < 5)
    return count


# --- Calendrier ouvré de l'organisation (0.3.1, P15) ---

METROPOLE = "metropole"
ALSACE_MOSELLE = "alsace-moselle"
REGIONS = (METROPOLE, ALSACE_MOSELLE)


@lru_cache(maxsize=64)
def alsace_moselle_holidays(year: int) -> frozenset[date]:
    """Les jours fériés de métropole, plus le Vendredi saint et le 26 décembre (Saint-Étienne)."""
    return french_holidays(year) | {easter(year) - timedelta(days=2), date(year, 12, 26)}


def holidays_of(year: int, region: str = METROPOLE) -> frozenset[date]:
    return alsace_moselle_holidays(year) if region == ALSACE_MOSELLE else french_holidays(year)


@dataclass(frozen=True)
class WorkCalendar:
    """Le calendrier ouvré d'une organisation : lundi à vendredi, hors fériés de sa région et hors
    jours non travaillés qu'elle a réglés (pont, fermeture). Un seul par organisation, pas de
    calendrier par personne (décision du 24/11).

    Module pur : les durées du planning se comptent en jours ouvrés avec lui.
    """

    region: str = METROPOLE
    days_off: frozenset[date] = field(default_factory=frozenset)

    def is_working(self, day: date) -> bool:
        return (
            day.weekday() < 5
            and day not in self.days_off
            and day not in holidays_of(day.year, self.region)
        )

    def next_working(self, day: date) -> date:
        """`day` s'il est ouvré, sinon le premier jour ouvré qui le suit."""
        current = day
        for _ in range(3700):  # garde-fou : une organisation qui fermerait tout ne bloque rien
            if self.is_working(current):
                return current
            current += timedelta(days=1)
        return day

    def previous_working(self, day: date) -> date:
        current = day
        for _ in range(3700):
            if self.is_working(current):
                return current
            current -= timedelta(days=1)
        return day

    def last_day(self, start: date, days: int) -> date:
        """Dernier jour (inclus) d'une tâche de `days` jours ouvrés qui commence à `start`."""
        current = self.next_working(start)
        for _ in range(max(days, 1) - 1):
            current = self.next_working(current + timedelta(days=1))
        return current

    def first_day(self, end: date, days: int) -> date:
        """Premier jour d'une tâche de `days` jours ouvrés qui se termine à `end` (inclus)."""
        current = self.previous_working(end)
        for _ in range(max(days, 1) - 1):
            current = self.previous_working(current - timedelta(days=1))
        return current

    def count(self, start: date, end: date) -> int:
        """Jours ouvrés de `start` à `end` inclus, sans parcourir les jours."""
        n = (end - start).days + 1
        if n <= 0:
            return 0
        weeks, rest = divmod(n, 7)
        first = start.weekday()
        total = weeks * 5 + sum(1 for i in range(rest) if (first + i) % 7 < 5)
        off: set[date] = {d for d in self.days_off if start <= d <= end}
        for year in range(start.year, end.year + 1):
            off |= {h for h in holidays_of(year, self.region) if start <= h <= end}
        return total - sum(1 for d in off if d.weekday() < 5)

    def working_length(self, start: date, end: date) -> int:
        """Durée d'une tâche en jours ouvrés, un jour au moins."""
        return max(1, self.count(start, end))


DEFAULT_CALENDAR = WorkCalendar()


def work_calendar(tenant) -> WorkCalendar:
    """Le calendrier réglé par une organisation (`work_region`, `work_days_off`), sans importer
    son modèle : l'objet reçu peut être un `Tenant` ou n'importe quoi qui en a les champs."""
    region = getattr(tenant, "work_region", None)
    region = region if region in REGIONS else METROPOLE
    off = set()
    for raw in getattr(tenant, "work_days_off", None) or []:
        try:
            off.add(date.fromisoformat(str(raw)))
        except ValueError:
            continue
    return WorkCalendar(region=region, days_off=frozenset(off))
