"""Les secteurs du bilan semestriel (6 décembre 2026) : `pilotage/secteurs.yaml`."""

from __future__ import annotations

from pathlib import Path

import yaml

from app.contextes.pilotage.domaine.bilan_semestriel import Secteur

__all__ = ["charger_les_secteurs"]


def charger_les_secteurs(referentiel: Path) -> list[Secteur]:
    """Absent : aucun secteur, tout le bilan va dans « Autres activités ». Mal formé : lève,
    et la sonde du pilotage le nomme."""
    chemin = referentiel / "pilotage" / "secteurs.yaml"
    if not chemin.is_file():
        return []
    donnees = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    return [Secteur.model_validate(s) for s in donnees.get("secteurs", [])]
