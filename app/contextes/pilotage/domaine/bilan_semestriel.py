"""Le bilan semestriel des nouveaux clients, par secteur d'activité (6 décembre 2026).

Compte rendu de réunion du 6 décembre 2026, point 8 : « à l'issue d'une période de six mois,
le bilan doit répartir l'ensemble des nouveaux clients par secteur d'activité, avec leurs
informations associées, afin d'analyser l'évolution de la clientèle ».

⚠️ CE QU'EST UN « NOUVEAU CLIENT »
Une entreprise dont l'entrée au cabinet tombe dans la période : sa première adhésion, sinon le
jour où le cabinet l'a prise en charge (`suivi_depuis`), sinon sa date de création (le cabinet
l'a créée). Une entreprise ancienne qui ré-adhère n'est pas nouvelle : c'est la PREMIÈRE
adhésion qui compte.

⚠️ LE SECTEUR SE LIT, IL NE SE DEVINE PAS
Il vient de l'activité déclarée, par les mots du référentiel (`pilotage/secteurs.yaml`). Ce qui
n'y correspond pas va dans « Autres activités », jamais dans un secteur « le plus proche ».
"""

from __future__ import annotations

import unicodedata
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "AUTRES",
    "ClientDuBilan",
    "SecteurDuBilan",
    "Secteur",
    "classer",
    "normaliser",
]

AUTRES = "Autres activités"


class Secteur(BaseModel):
    model_config = ConfigDict(frozen=True)

    nom: str = Field(min_length=2)
    mots: tuple[str, ...] = Field(min_length=1)


class ClientDuBilan(BaseModel):
    niu: str
    denomination: str
    forme_juridique: str
    activite: str | None
    regime: str | None
    ville: str | None
    entree_le: date


class SecteurDuBilan(BaseModel):
    secteur: str
    nombre: int
    clients: list[ClientDuBilan]


def normaliser(texte: str) -> str:
    """Sans accents ni majuscules : « Bâtiment » et « batiment » se rejoignent."""
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).lower()


def classer(textes: list[str], secteurs: list[Secteur]) -> str:
    """Le premier secteur dont un mot figure dans l'un des textes ; sinon « Autres »."""
    lu = " ".join(normaliser(t) for t in textes if t)
    if not lu.strip():
        return AUTRES
    for secteur in secteurs:
        if any(normaliser(m) in lu for m in secteur.mots):
            return secteur.nom
    return AUTRES
