"""Le bilan semestriel des nouveaux clients, par secteur (6 décembre 2026), sous `/pilotage`.

Compte rendu de réunion du 6 décembre 2026, point 8. Voir `domaine/bilan_semestriel.py` pour
ce qu'est un nouveau client et comment son secteur se lit. Lecture de la direction
(`LIRE_PILOTAGE`), comme le reste du pilotage.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.contextes.pilotage.adaptateurs.entrant.sources import depot_dossiers
from app.contextes.pilotage.adaptateurs.sortant.secteurs_yaml import charger_les_secteurs
from app.contextes.pilotage.domaine.bilan_semestriel import (
    AUTRES,
    ClientDuBilan,
    Secteur,
    SecteurDuBilan,
    classer,
)
from app.contextes.transverse.api import AccesRequis, Permission, exiger
from app.infrastructure.config import configuration
from app.partage.horloge import aujourd_hui

__all__ = ["bilan_du_semestre", "routeur"]

routeur = APIRouter(prefix="/pilotage", tags=["Pilotage · bilan semestriel"])


class BilanSemestriel(BaseModel):
    du: date
    au: date
    total: int
    secteurs: list[SecteurDuBilan]
    #: D'où viennent les secteurs : le cabinet ajuste ce fichier.
    source_des_secteurs: str


def _secteurs() -> list[Secteur]:
    return charger_les_secteurs(configuration().dossier_referentiel)


def _six_mois_avant(au: date) -> date:
    """Six mois jour pour jour, bornes comprises : du 7 juin au 6 décembre, du 1er janvier au
    30 juin. On recule de six mois le lendemain de la fin."""
    lendemain = au + timedelta(days=1)
    mois = lendemain.month - 6
    annee = lendemain.year + (mois - 1) // 12
    mois = (mois - 1) % 12 + 1
    dernier = (date(annee + (mois == 12), mois % 12 + 1, 1) - timedelta(days=1)).day
    return date(annee, mois, min(lendemain.day, dernier))


def _entree(entreprise) -> date:
    if entreprise.adhesions:
        return min(a.debut for a in entreprise.adhesions)
    return entreprise.suivi_depuis or entreprise.date_creation


def bilan_du_semestre(au: date) -> BilanSemestriel:
    du = _six_mois_avant(au)
    secteurs = _secteurs()
    groupes: dict[str, list[ClientDuBilan]] = {}
    for e in depot_dossiers().lister():
        entree = _entree(e)
        if not (du <= entree <= au):
            continue
        fiche = e.fiche_dsf
        textes = [e.activite or ""] + [a.designation for a in (fiche.activites if fiche else ())]
        try:
            regime = e.regime_au(au).value
        except Exception:  # noqa: BLE001 — un régime illisible n'écarte pas le client du bilan
            regime = None
        groupes.setdefault(classer(textes, secteurs), []).append(
            ClientDuBilan(
                niu=e.niu,
                denomination=e.denomination,
                forme_juridique=getattr(e.forme_juridique, "value", str(e.forme_juridique)),
                activite=e.activite,
                regime=regime,
                ville=(fiche.ville if fiche else None) or e.siege,
                entree_le=entree,
            )
        )
    ordre = [s.nom for s in secteurs] + [AUTRES]
    lignes = [
        SecteurDuBilan(
            secteur=nom,
            nombre=len(groupes[nom]),
            clients=sorted(groupes[nom], key=lambda c: (c.entree_le, c.denomination)),
        )
        for nom in sorted(groupes, key=lambda n: (-len(groupes[n]), ordre.index(n)))
    ]
    return BilanSemestriel(
        du=du,
        au=au,
        total=sum(s.nombre for s in lignes),
        secteurs=lignes,
        source_des_secteurs="pilotage/secteurs.yaml",
    )


@routeur.get(
    "/bilan-semestriel",
    summary="Les nouveaux clients des six derniers mois, par secteur d'activité",
)
def lire_le_bilan_semestriel(
    acces: AccesRequis,
    au: date | None = Query(None, description="Dernier jour de la période ; défaut : aujourd'hui"),
) -> BilanSemestriel:
    exiger(acces, Permission.LIRE_PILOTAGE)
    return bilan_du_semestre(au or aujourd_hui())
