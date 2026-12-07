"""Retours de recette du 27 novembre 2026 (document « Modifs1 »), traités le 4 décembre.

* la domiciliation commerciale n'est plus proposée : elle sort du catalogue du jour,
  sans effacer les devis et dossiers anciens qui la citent ;
* l'impôt libératoire n'existe plus : la formule s'appelle « Impôt général synthétique » ;
* le centre divisionnaire des impôts est remplacé par le CFLP (le code reste CDI).
"""

from __future__ import annotations

from datetime import date

from app.contextes.souscription.adaptateurs.sortant.catalogue_offre import (
    CATALOGUE,
    DepotServicesMemoire,
)


def _codes(jour: date) -> set[str]:
    return {s.code for s in DepotServicesMemoire().charger(jour)}


def test_la_domiciliation_sort_du_catalogue_le_jour_de_son_retrait():
    assert "DOMICILIATION" in _codes(date(2026, 12, 3))
    assert "DOMICILIATION" not in _codes(date(2026, 12, 4))
    # Les autres services restent proposés.
    assert {"ADHESION", "PAIE", "DSF", "FORMATION", "CREATION"} <= _codes(date(2026, 12, 4))


def test_la_formule_s_appelle_impot_general_synthetique():
    adhesion = next(s for s in CATALOGUE if s.code == "ADHESION")
    (formule,) = [f for f in adhesion.formules if f.code == "LIBERATOIRE"]
    assert formule.libelle == "Impôt général synthétique (IGS)"
    libelles = " ".join(f.libelle for s in CATALOGUE for f in s.formules)
    assert "libératoire" not in libelles.lower()


def test_le_centre_cdi_s_affiche_cflp():
    from pathlib import Path

    texte = Path("Docs/referentiel/portefeuille/espace_adherent.yaml").read_text(encoding="utf-8")
    assert 'CDI: "Centre de fiscalité locale et des particuliers (CFLP)"' in texte
