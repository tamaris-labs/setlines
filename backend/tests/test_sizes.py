"""Un test par taille (P11, 0.6.5) : aucun article d'aide ni aucune étape des premiers pas montrés
ne mène à un module coupé, en Équipe, Structure et Portefeuille, pour chaque usage. Le menu, les
liens et la palette ont leur pendant dans l'interface (`src/lib/sizes.test.ts`)."""

import pytest

from app.collaboration.help import ARTICLES
from app.collaboration.help_steps import STEPS
from app.organisation.modules import PRESETS, compose, module_of_link, shown

USAGES = {"projets": (False, True), "pilotage": (True, False), "complet": (True, True)}


@pytest.mark.parametrize("size", sorted(PRESETS))
@pytest.mark.parametrize("usage", sorted(USAGES))
def test_nothing_shown_leads_to_a_cut_module(size, usage):
    hidden = compose(*USAGES[usage], set(PRESETS[size]))
    for item in [*ARTICLES, *STEPS.values()]:
        if not shown(item.module, item.link, hidden):
            continue
        # Montré : ni son module, ni l'écran de son lien ne sont coupés
        assert item.module not in hidden, (size, usage, item.id)
        assert module_of_link(item.link) not in hidden, (size, usage, item.id, item.link)


def test_each_size_hides_something_but_portfolio():
    """Garde-fou du test : les deux petites tailles coupent bien des modules."""
    assert PRESETS["equipe"] > PRESETS["structure"] > PRESETS["portefeuille"] == set()
