"""Compte rendu de réunion du 6 décembre 2026, point 8 : le bilan semestriel répartit les
nouveaux clients par secteur d'activité."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

from app.contextes.pilotage.adaptateurs.entrant.routes_bilan_semestriel import _six_mois_avant
from app.contextes.pilotage.domaine.bilan_semestriel import AUTRES, Secteur, classer
from tests.conftest import exige_postgresql, ouvrir_une_session

REFERENTIEL = (
    Path(__file__).resolve().parents[1] / "Docs" / "referentiel" / "pilotage" / "secteurs.yaml"
)


def _secteurs():
    return [Secteur.model_validate(s) for s in yaml.safe_load(REFERENTIEL.read_text())["secteurs"]]


class TestLeSecteur:
    def test_les_activites_de_la_demonstration_se_classent(self):
        s = _secteurs()
        assert (
            classer(["Construction de bâtiments résidentiels"], s) == "Bâtiment et travaux publics"
        )
        assert classer(["Commerce général de détail"], s) == "Commerce"
        assert (
            classer(["Boulangerie et pâtisserie"], s) == "Boulangerie et transformation alimentaire"
        )
        assert classer(["Culture, collecte et négoce de produits agricoles"], s) == (
            "Agriculture, élevage et pêche"
        )
        assert classer(["Conseil en gestion et assistance administrative"], s) == (
            "Conseil et services aux entreprises"
        )
        assert classer(["Activités hospitalières et soins ambulatoires"], s) == "Santé"

    def test_sans_accents_ni_majuscules(self):
        assert classer(["BÂTIMENT"], _secteurs()) == "Bâtiment et travaux publics"

    def test_ce_qui_ne_se_classe_pas_va_dans_autres(self):
        assert classer(["Activité inconnue xyz"], _secteurs()) == AUTRES
        assert classer([""], _secteurs()) == AUTRES


class TestLaPeriode:
    def test_six_mois_jour_pour_jour(self):
        assert _six_mois_avant(date(2026, 12, 6)) == date(2026, 6, 7)
        assert _six_mois_avant(date(2026, 6, 30)) == date(2026, 1, 1)
        assert _six_mois_avant(date(2026, 8, 31)) == date(2026, 3, 1)


@exige_postgresql
class TestLaRoute:
    def test_la_direction_lit_le_bilan_et_les_autres_non(self, plateforme):
        client = plateforme
        client.cookies.clear()
        ouvrir_une_session(client, "b.mballa@cga-brcg.cm")
        lu = client.get("/pilotage/bilan-semestriel", params={"au": "2026-12-06"})
        assert lu.status_code == 200, lu.text
        corps = lu.json()
        assert corps["du"] == "2026-06-07" and corps["au"] == "2026-12-06"
        assert corps["total"] == sum(s["nombre"] for s in corps["secteurs"])
        for s in corps["secteurs"]:
            for c in s["clients"]:
                assert "2026-06-07" <= c["entree_le"] <= "2026-12-06"
        client.cookies.clear()
        ouvrir_une_session(client, "l.fotso@cga-brcg.cm")
        assert client.get("/pilotage/bilan-semestriel").status_code == 403

    def test_le_nouveau_client_est_classe_et_la_readhesion_ne_compte_pas(self, plateforme):
        client = plateforme
        client.cookies.clear()
        ouvrir_une_session(client, "b.mballa@cga-brcg.cm")
        # Première adhésion le 1er janvier 2024 : nouveau client du premier semestre 2024.
        s1 = client.get("/pilotage/bilan-semestriel", params={"au": "2024-06-30"}).json()
        assert s1["du"] == "2024-01-01"
        clients = {c["niu"]: (s["secteur"], c) for s in s1["secteurs"] for c in s["clients"]}
        assert "P027788990011M" in clients, s1
        assert clients["P027788990011M"][1]["entree_le"] == "2024-01-01"
        # Adhérent depuis 2018, ré-adhérent le 1er juillet 2022 : pas un nouveau client.
        s2 = client.get("/pilotage/bilan-semestriel", params={"au": "2022-12-31"}).json()
        assert "M093344556677N" not in {c["niu"] for s in s2["secteurs"] for c in s["clients"]}
