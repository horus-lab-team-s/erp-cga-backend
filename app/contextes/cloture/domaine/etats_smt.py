"""Le bilan et le compte de résultat du Système minimal de trésorerie (11 novembre 2026).

─────────────────────────────────────────────────────────────────────────────────
POURQUOI CE MODULE

La DSF d'un adhérent à l'IGS se dépose au modèle officiel « SMT » (décret n° 2019/262,
art. 6). Sa feuille « MOD BILAN » n'a pas de codes REF : un bilan simplifié de neuf lignes
et un compte de résultat de TRÉSORERIE, ramené au résultat par trois variations.

Les adhérents tiennent pourtant une comptabilité d'engagement. Les encaissements et les
décaissements se reconstituent donc à partir des écritures (voir
`Docs/dsf-smt-regle-de-passage.md`, dont ce module tranche les questions ouvertes).

LA RÈGLE DE SIGNE, LUE DANS LE MODÈLE LUI-MÊME

Le modèle écrit « RÉSULTAT EXERCICE (G = C − D + E − F) », avec « − variations des
stocks », « − variations des créances », « + variations des dettes ». Pour que G retombe
sur le résultat d'engagement, chaque variation se porte en **N-1 moins N** : un stock qui
monte donne une variation négative, que « − D » ajoute au résultat. C'est la seule lecture
qui rende la formule juste ; elle est vérifiée à chaque fichier (voir le contrôle).

LE CONTRÔLE QUI REND LA RÈGLE VÉRIFIABLE

G doit égaler le résultat comptable de l'exercice (classes 6, 7 et 8). Sinon, aucun fichier
ne sort et l'écart est nommé : il signale une écriture de stock qui ne passe pas par
603 ou 73, ou un compte sans ligne.

⚠️ À FAIRE CONFIRMER par l'expert-comptable du cabinet avant le premier dépôt réel, comme
la table du modèle Normal (`etats_dgi.py`).
─────────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

__all__ = ["LIBELLES_SMT", "PREFIXES_SMT", "EtatsSmt", "etablir_les_etats_smt"]

ZERO = Decimal(0)

#: Les lignes du bilan SMT (feuille « MOD BILAN »), dans l'ordre du modèle.
LIGNES_ACTIF = ("immobilisations", "stocks", "clients_et_debiteurs", "caisse", "banque")
LIGNES_PASSIF = ("compte_exploitant", "resultat", "emprunt", "fournisseurs_et_crediteurs")
#: Le compte de résultat, dans l'ordre du modèle.
LIGNES_RESULTAT = (
    "recettes_ventes",
    "autres_recettes",
    "depenses_achats",
    "depenses_loyers",
    "depenses_salaires",
    "depenses_impots",
    "charges_interets",
    "autres_depenses",
    "variation_stocks",
    "variation_creances",
    "variation_dettes",
    "dotations",
)


#: 4 décembre 2026 : le code et le libellé de chaque ligne, tels que la liasse les affiche.
#:
#: ⚠️ La liasse SMT (écran, PDF, empreinte de la version) se bâtissait sur un plan
#: simplifié (`postes.py`), en valeur absolue : une perte reportée (1291) y devenait une
#: ressource, le résultat antérieur (13) et les comptes 851 et 871 n'y avaient pas de ligne,
#: et la DSF d'un dossier à l'IGS était refusée dès son deuxième exercice, quand le fichier
#: officiel, lui, sortait. Elle lit désormais CE calcul, comme le Système Normal lit
#: `etats_dgi.py` : l'écran et le fichier ne peuvent plus se contredire.
#:
#: Le modèle n'a pas de codes REF. Ceux du compte de résultat reprennent ses lettres
#: (A recettes, B dépenses, D et E variations, F dotations) ; ceux du bilan sont les nôtres.
LIBELLES_SMT: dict[str, tuple[str, str]] = {
    "immobilisations": ("IM", "Immobilisations"),
    "stocks": ("ST", "Stocks"),
    "clients_et_debiteurs": ("CL", "Clients et débiteurs divers"),
    "caisse": ("CS", "Caisse"),
    "banque": ("BQ", "Banque (en + ou en -)"),
    "compte_exploitant": ("CE", "Compte exploitant"),
    "resultat": ("RE", "Résultat exercice"),
    "emprunt": ("EM", "Emprunt"),
    "fournisseurs_et_crediteurs": ("FO", "Fournisseurs et créditeurs divers"),
    "recettes_ventes": ("A1", "Recettes sur ventes ou prestations de services"),
    "autres_recettes": ("A2", "Autres recettes sur activités"),
    "depenses_achats": ("B1", "Dépenses sur achats"),
    "depenses_loyers": ("B2", "Dépenses sur loyers"),
    "depenses_salaires": ("B3", "Dépenses sur salaires"),
    "depenses_impots": ("B4", "Dépenses sur impôts et taxes"),
    "charges_interets": ("B5", "Charge d'intérêts"),
    "autres_depenses": ("B6", "Autres dépenses sur activités"),
    "variation_stocks": ("D1", "Variations des stocks N/N-1 (à retrancher)"),
    "variation_creances": ("D2", "Variations des créances N/N-1 (à retrancher)"),
    "variation_dettes": ("E", "Variations des dettes d'exploitation N/N-1 (à ajouter)"),
    "dotations": ("F", "Dotations amortissements"),
}


def _commence(compte: str, prefixes: Iterable[str]) -> bool:
    return any(compte.startswith(p) for p in prefixes)


@dataclass(frozen=True)
class EtatsSmt:
    actif: dict[str, Decimal]
    passif: dict[str, Decimal]
    resultat: dict[str, Decimal]
    #: A, B, C et G du modèle ; les totaux du bilan.
    total_recettes: Decimal
    total_depenses: Decimal
    solde_de_tresorerie: Decimal
    resultat_g: Decimal
    resultat_comptable: Decimal
    total_actif: Decimal
    total_passif: Decimal
    comptes_non_couverts: list[str] = field(default_factory=list)
    #: 4 décembre 2026 : les comptes qui alimentent chaque ligne, la trace que la liasse
    #: affiche (« d'où vient ce montant ? »), comme `EtatsDgi.comptes`.
    comptes: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def equilibre(self) -> bool:
        return self.total_actif == self.total_passif

    @property
    def concorde(self) -> bool:
        """G égale le résultat comptable : la règle de passage tient pour ce dossier."""
        return self.resultat_g == self.resultat_comptable


def _bilan(
    soldes: dict[str, Decimal],
) -> tuple[dict[str, Decimal], dict[str, Decimal], list[str], dict[str, list[str]]]:
    actif = dict.fromkeys(LIGNES_ACTIF, ZERO)
    passif = dict.fromkeys(LIGNES_PASSIF, ZERO)
    non_couverts: list[str] = []
    sources: dict[str, list[str]] = {}

    def porter(cote: dict[str, Decimal], ligne: str, compte: str, montant: Decimal) -> None:
        cote[ligne] += montant
        sources.setdefault(ligne, []).append(compte)

    for compte, solde in sorted(soldes.items()):
        if solde == 0:
            continue
        classe = compte[0]
        if classe == "2":
            porter(actif, "immobilisations", compte, solde)  # 28 et 29 viennent en déduction
        elif classe == "3":
            porter(actif, "stocks", compte, solde)
        elif classe == "4":
            if compte.startswith("49"):
                porter(actif, "clients_et_debiteurs", compte, solde)
            elif solde > 0:
                porter(actif, "clients_et_debiteurs", compte, solde)
            else:
                porter(passif, "fournisseurs_et_crediteurs", compte, -solde)
        elif classe == "5":
            if compte.startswith("57"):
                porter(actif, "caisse", compte, solde)
            else:
                porter(actif, "banque", compte, solde)  # « en + ou en − »
        elif classe == "1":
            if _commence(compte, ("16", "17")):
                porter(passif, "emprunt", compte, -solde)
            else:
                # 4 décembre 2026 : le résultat antérieur (13) et le report à nouveau
                # débiteur (1291) y viennent signés. Un 1291 débiteur DIMINUE le compte
                # de l'exploitant : c'est une perte, pas une ressource.
                porter(passif, "compte_exploitant", compte, -solde)
        elif classe not in "678":
            non_couverts.append(compte)
    return actif, passif, non_couverts, sources


def _total(
    soldes: dict[str, Decimal], prefixes: Iterable[str], sauf: Iterable[str] = ()
) -> Decimal:
    return sum(
        (s for c, s in soldes.items() if _commence(c, prefixes) and not _commence(c, sauf)),
        ZERO,
    )


#: Comptes de résultat et leur ligne. Un compte de classe 6, 7 ou 8 hors de ces préfixes
#: est rendu dans `comptes_non_couverts`, jamais rangé d'office.
_PRODUITS_AUTRES = ("71", "72", "75", "77", "78", "79", "82", "84", "86", "88")
_DEPENSES_AUTRES = ("61", "62", "63", "65", "81", "83", "87")
_DOTATIONS = ("68", "69", "85")
_COUVERTS = (
    "70",
    "73",
    *_PRODUITS_AUTRES,
    "60",
    "622",
    *_DEPENSES_AUTRES,
    "64",
    "66",
    "67",
    "89",
    *_DOTATIONS,
)


def _creances(soldes: dict[str, Decimal]) -> Decimal:
    """Les clients, nets des avances reçues (41)."""
    return _total(soldes, ("41",))


def _dettes(soldes: dict[str, Decimal]) -> Decimal:
    """Les fournisseurs d'exploitation, en positif (40)."""
    return -_total(soldes, ("40",))


def _stocks(soldes: dict[str, Decimal]) -> Decimal:
    """Les stocks bruts : la dépréciation (39) passe par 659 et 759, déjà au résultat."""
    return _total(soldes, ("3",), sauf=("39",))


#: 4 décembre 2026 : (préfixes, préfixes exclus) de chaque ligne du compte de résultat,
#: lus par le calcul ci-dessous ET par le plan affiché (`/cloture/plan-liasse`) : une
#: seule déclaration, pour que le plan ne décrive pas autre chose que ce qui est calculé.
#: Les variations se lisent sur les soldes d'ouverture et de clôture de ces comptes.
_LIGNES_DE_RESULTAT: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "recettes_ventes": (("70", "41"), ()),
    "autres_recettes": (_PRODUITS_AUTRES, ()),
    "depenses_achats": (("60", "40"), ("603",)),
    "depenses_loyers": (("622",), ()),
    "depenses_salaires": (("66",), ()),
    "depenses_impots": (("64", "89"), ()),
    "charges_interets": (("67",), ()),
    "autres_depenses": (_DEPENSES_AUTRES, ("622",)),
    "variation_stocks": (("3",), ("39",)),
    "variation_creances": (("41",), ()),
    "variation_dettes": (("40",), ()),
    "dotations": (_DOTATIONS, ()),
}

#: Les préfixes de chaque ligne, pour le plan affiché. Au bilan, la classe 4 va aux
#: clients si son solde est débiteur, aux fournisseurs s'il est créditeur ; la classe 1
#: (hors 16 et 17) au compte de l'exploitant, 13 et 1291 compris.
PREFIXES_SMT: dict[str, tuple[str, ...]] = {
    "immobilisations": ("2",),
    "stocks": ("3",),
    "clients_et_debiteurs": ("4",),
    "caisse": ("57",),
    "banque": ("5",),
    "compte_exploitant": ("1",),
    "emprunt": ("16", "17"),
    "fournisseurs_et_crediteurs": ("4",),
    **{ligne: prefixes for ligne, (prefixes, _) in _LIGNES_DE_RESULTAT.items()},
}


def _comptes_de(*soldes: dict[str, Decimal], ligne: str) -> tuple[str, ...]:
    prefixes, sauf = _LIGNES_DE_RESULTAT[ligne]
    return tuple(
        sorted(
            {
                c
                for s in soldes
                for c, v in s.items()
                if v and _commence(c, prefixes) and not _commence(c, sauf)
            }
        )
    )


def etablir_les_etats_smt(soldes: dict[str, Decimal], *, ouverture: dict[str, Decimal]) -> EtatsSmt:
    """`soldes` : par compte, débit moins crédit à la clôture (écritures validées de
    l'exercice, à-nouveaux compris). `ouverture` : les soldes d'ouverture (à-nouveaux)."""
    actif, passif, non_couverts, sources = _bilan(soldes)

    resultat_comptable = -_total(soldes, ("6", "7", "8"))
    passif["resultat"] = resultat_comptable
    for compte, solde in sorted(soldes.items()):
        if solde and compte[0] in "678" and not _commence(compte, _COUVERTS):
            non_couverts.append(compte)

    # N-1 moins N : la lecture qui rend juste G = C − D + E − F (voir l'en-tête).
    variation_stocks = _stocks(ouverture) - _stocks(soldes)
    variation_creances = _creances(ouverture) - _creances(soldes)
    variation_dettes = _dettes(ouverture) - _dettes(soldes)

    ventes = -_total(soldes, ("70",))
    achats = _total(soldes, ("60",), sauf=("603",))
    resultat = {
        # Ce qui a été encaissé : les ventes, moins ce que les clients doivent de plus.
        "recettes_ventes": ventes + variation_creances,
        "autres_recettes": -_total(soldes, _PRODUITS_AUTRES),
        # Ce qui a été payé : les achats, moins ce qui reste dû de plus aux fournisseurs.
        "depenses_achats": achats + variation_dettes,
        "depenses_loyers": _total(soldes, ("622",)),
        "depenses_salaires": _total(soldes, ("66",)),
        "depenses_impots": _total(soldes, ("64", "89")),
        "charges_interets": _total(soldes, ("67",)),
        "autres_depenses": _total(soldes, _DEPENSES_AUTRES, sauf=("622",)),
        "variation_stocks": variation_stocks,
        "variation_creances": variation_creances,
        "variation_dettes": variation_dettes,
        "dotations": _total(soldes, _DOTATIONS),
    }
    total_recettes = resultat["recettes_ventes"] + resultat["autres_recettes"]
    total_depenses = sum((resultat[k] for k in LIGNES_RESULTAT[2:8]), ZERO)
    solde = total_recettes - total_depenses
    d = resultat["variation_stocks"] + resultat["variation_creances"]
    resultat_g = solde - d + resultat["variation_dettes"] - resultat["dotations"]
    # La production stockée (73) n'a pas de ligne : elle est la variation des stocks
    # produits, déjà portée par « variations des stocks ».
    comptes = {ligne: tuple(sorted(c)) for ligne, c in sources.items()}
    for ligne in LIGNES_RESULTAT:
        trace = _comptes_de(soldes, ouverture, ligne=ligne)
        if trace:
            comptes[ligne] = trace
    return EtatsSmt(
        actif=actif,
        passif=passif,
        resultat=resultat,
        total_recettes=total_recettes,
        total_depenses=total_depenses,
        solde_de_tresorerie=solde,
        resultat_g=resultat_g,
        resultat_comptable=resultat_comptable,
        total_actif=sum(actif.values(), ZERO),
        total_passif=sum(passif.values(), ZERO),
        comptes_non_couverts=sorted(set(non_couverts)),
        comptes=comptes,
    )
