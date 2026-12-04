"""L'assemblage de la liasse à partir de la balance définitive.

─────────────────────────────────────────────────────────────────────────────────
CE QUE CE MODULE FAIT, ET CE QU'IL REFUSE DE FAIRE

Il **ventile** les soldes de la balance dans les postes de la liasse, calcule le
résultat, et vérifie la cohérence des états. Il ne corrige rien : une balance
déséquilibrée produit une liasse déséquilibrée **et un contrôle en échec**, pas un
ajustement silencieux.

C'est le point qui sépare un outil comptable défendable d'un outil qui « marche » :
la tentation d'équilibrer d'office par un poste d'écart est grande, et elle
transforme une erreur visible en erreur invisible.

LE RÉSULTAT SE CALCULE DEUX FOIS, ET C'EST VOULU

Une fois par le compte de résultat (produits − charges), une fois par le bilan
(actif − passif hors résultat). Les deux doivent coïncider. C'est le contrôle
inter-états le plus important de SYSCOHADA, et il n'a de valeur que parce que les
deux chemins sont indépendants : les faire dériver l'un de l'autre rendrait le
contrôle toujours satisfait et parfaitement inutile.
─────────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.contextes.cloture.domaine.entites import (
    ControleCoherence,
    LigneLiasse,
    SensPoste,
    SystemeDsf,
)
from app.contextes.cloture.domaine.etats_dgi import (
    ACTIF,
    COMPTE_DE_RESULTAT,
    PASSIF,
    etablir_les_etats_dgi,
)
from app.contextes.cloture.domaine.etats_smt import (
    LIBELLES_SMT,
    LIGNES_ACTIF,
    LIGNES_PASSIF,
    LIGNES_RESULTAT,
    etablir_les_etats_smt,
)
from app.contextes.comptabilite.api import SoldeCompte

__all__ = [
    "EtatsFinanciers",
    "assembler_les_etats",
    "determiner_le_systeme",
]


@dataclass(frozen=True)
class EtatsFinanciers:
    """Le bilan et le compte de résultat, ventilés et contrôlés."""

    systeme: SystemeDsf
    lignes: tuple[LigneLiasse, ...]
    #: Les comptes que le plan de correspondance ne couvre pas.
    #:
    #: ⚠️ Jamais rangés dans un poste « divers ». Le fourre-tout équilibre le
    #: bilan en dissimulant exactement ce qu'il faudrait voir.
    comptes_non_couverts: tuple[str, ...]
    controles: tuple[ControleCoherence, ...]
    #: Vrai si le classement en Système Normal ou Minimal repose sur un seuil
    #: non encore validé.
    systeme_non_valide: bool = False

    def _somme(self, sens: SensPoste) -> Decimal:
        return sum((ligne.montant for ligne in self.lignes if ligne.sens is sens), Decimal(0))

    @property
    def total_actif(self) -> Decimal:
        return self._somme(SensPoste.ACTIF)

    @property
    def total_passif(self) -> Decimal:
        return self._somme(SensPoste.PASSIF)

    @property
    def total_charges(self) -> Decimal:
        return self._somme(SensPoste.CHARGE)

    @property
    def total_produits(self) -> Decimal:
        return self._somme(SensPoste.PRODUIT)

    @property
    def resultat_comptable(self) -> Decimal:
        """Produits moins charges — le chemin du compte de résultat."""
        return self.total_produits - self.total_charges

    @property
    def resultat_par_le_bilan(self) -> Decimal:
        """Actif moins passif — l'autre chemin, indépendant du premier.

        Le résultat de l'exercice n'est pas encore affecté aux capitaux propres à
        la date de clôture : il est donc l'écart entre l'actif et le passif tel
        qu'il ressort de la balance.
        """
        return self.total_actif - self.total_passif

    @property
    def coherent(self) -> bool:
        return all(c.satisfait for c in self.controles)


def determiner_le_systeme(regime: str) -> tuple[SystemeDsf, bool]:
    """Le système de présentation de la DSF, constaté sur le RÉGIME FISCAL du dossier.

    ─────────────────────────────────────────────────────────────────────────
    ⚠️ 15 OCTOBRE 2026 : AU CAMEROUN, C'EST LE RÉGIME QUI DÉCIDE, PAS UN SEUIL

    Le décret n° 2019/262 du 28 mai 2019 (art. 5 et 6, reproduit au CGI 2026) :
    le Système Normal pour le régime du réel ; le Système Minimal de Trésorerie
    pour l'ancien régime simplifié. Celui-ci est supprimé (CGI art. 93 ter) : ce
    sont les contribuables à l'IGS tenus à une comptabilité (CGI art. C 44, dès
    10 M FCFA) qui la tiennent au SMT.

    La plateforme comparait le chiffre d'affaires au seuil de l'AUDCIF (art. 13),
    unique puis par activité : une règle OHADA générale, que le décret camerounais
    remplace. Le seuil, c'est le RÉGIME qui l'a déjà appliqué (art. 93 quater).

    Rend le système et un drapeau de réserve : un régime inconnu donne le Système
    Normal (le droit commun, que le portail accepte toujours) et se signale.
    ─────────────────────────────────────────────────────────────────────────
    """
    if regime == "REEL":
        return SystemeDsf.NORMAL, False
    if regime == "IGS":
        return SystemeDsf.MINIMAL, False
    return SystemeDsf.NORMAL, True


def assembler_les_etats(
    soldes: list[SoldeCompte],
    systeme: SystemeDsf,
    *,
    systeme_non_valide: bool = False,
    ouverture: dict[str, Decimal] | None = None,
) -> EtatsFinanciers:
    """Ventile la balance dans les lignes du modèle officiel, puis contrôle les états.

    ─────────────────────────────────────────────────────────────────────────
    ⚠️ 4 DÉCEMBRE 2026 : LES DEUX SYSTÈMES LISENT LE CALCUL DU FICHIER DÉPOSÉ

    Le Système Normal lit `etats_dgi.py` depuis le 15 octobre. Le Système Minimal
    (IGS) lisait encore un plan simplifié, montants en valeur absolue : une perte
    reportée (1291 débiteur) y comptait comme une ressource, le résultat antérieur
    (13) et les comptes 851 et 871 n'avaient pas de ligne, et la préparation de la
    DSF était refusée (409) alors que le fichier SMT, lui, sortait. Il lit désormais
    `etats_smt.py` : l'écran, le PDF, l'empreinte et le fichier viennent d'un seul
    calcul. Les montants sont SIGNÉS comme sur le modèle (banque « en + ou en - »).

    `ouverture` : les soldes des à-nouveaux de l'exercice, dont le SMT tire ses
    variations (stocks, créances, dettes). Absent, l'exercice n'a pas d'à-nouveau
    (premier exercice) ; le Système Normal ne le lit pas.
    ─────────────────────────────────────────────────────────────────────────
    """
    if systeme is SystemeDsf.NORMAL:
        lignes, non_couverts = _lignes_officielles(soldes)
    else:
        lignes, non_couverts = _lignes_smt(soldes, ouverture or {})
    etats = EtatsFinanciers(
        systeme=systeme,
        lignes=lignes,
        comptes_non_couverts=non_couverts,
        controles=(),
        systeme_non_valide=systeme_non_valide,
    )
    return EtatsFinanciers(
        systeme=etats.systeme,
        lignes=etats.lignes,
        comptes_non_couverts=etats.comptes_non_couverts,
        controles=_controler(etats, soldes),
        systeme_non_valide=systeme_non_valide,
    )


#: Le sens de chaque ligne du compte de résultat SMT dans la liasse. G = C - D + E - F :
#: les recettes (A) et la variation des dettes (E) s'ajoutent, le reste se retranche. Les
#: produits moins les charges de la liasse donnent ainsi G, le résultat du modèle.
_SENS_DU_RESULTAT_SMT = {
    "recettes_ventes": SensPoste.PRODUIT,
    "autres_recettes": SensPoste.PRODUIT,
    "variation_dettes": SensPoste.PRODUIT,
}


def _lignes_smt(
    soldes: list[SoldeCompte], ouverture: dict[str, Decimal]
) -> tuple[tuple[LigneLiasse, ...], tuple[str, ...]]:
    """Le Système Minimal de trésorerie, lu sur `etablir_les_etats_smt` (4 décembre 2026).

    Même convention que `_lignes_officielles` : le résultat de l'exercice n'est pas une
    ligne du passif, il se déduit du bilan, et c'est ce que le contrôle de concordance
    compare au résultat du compte de résultat (G). Le contrôle de la liasse vaut donc
    celui du fichier (« G retombe sur le résultat comptable »).
    """
    etats = etablir_les_etats_smt({s.compte: s.solde for s in soldes}, ouverture=ouverture)
    lignes: list[LigneLiasse] = []

    def ajouter(cle: str, sens: SensPoste, montant: Decimal) -> None:
        comptes = etats.comptes.get(cle, ())
        if montant == 0 and not comptes:
            return
        code, libelle = LIBELLES_SMT[cle]
        lignes.append(
            LigneLiasse(poste=code, libelle=libelle, sens=sens, montant=montant, comptes=comptes)
        )

    for cle in LIGNES_ACTIF:
        ajouter(cle, SensPoste.ACTIF, etats.actif[cle])
    for cle in LIGNES_PASSIF:
        if cle != "resultat":
            ajouter(cle, SensPoste.PASSIF, etats.passif[cle])
    for cle in LIGNES_RESULTAT:
        ajouter(cle, _SENS_DU_RESULTAT_SMT.get(cle, SensPoste.CHARGE), etats.resultat[cle])
    return tuple(lignes), tuple(etats.comptes_non_couverts)


def _lignes_officielles(
    soldes: list[SoldeCompte],
) -> tuple[tuple[LigneLiasse, ...], tuple[str, ...]]:
    """Le Système Normal aux codes REF officiels du modèle DGI (15 octobre 2026).

    ⚠️ La liasse portait des codes qui ressemblaient aux codes officiels sans en avoir
    le sens (AI pour les incorporelles, AZ pour les amortissements…). Elle lit
    désormais la table officielle (`etats_dgi.py`), la même que le fichier déposé :
    l'écran, le PDF et le fichier DGI disent la même chose, ligne pour ligne.

    Les lignes sont celles de DÉTAIL, montants signés comme sur le modèle (l'actif
    net d'amortissements, l'apporteur non appelé en négatif). Le résultat de
    l'exercice (CJ) n'y figure pas : il se déduit du bilan, et c'est ce que le
    contrôle de concordance compare au compte de résultat.
    """
    etats = etablir_les_etats_dgi({s.compte: s.solde for s in soldes})
    lignes: list[LigneLiasse] = []

    def ajouter(code: str, libelle: str, sens: SensPoste, montant: Decimal) -> None:
        if montant == 0 and code not in etats.comptes:
            return
        lignes.append(
            LigneLiasse(
                poste=code,
                libelle=libelle,
                sens=sens,
                montant=montant,
                comptes=etats.comptes.get(code, ()),
            )
        )

    for code, libelle, _ in ACTIF:
        ajouter(code, libelle, SensPoste.ACTIF, etats.actif[code].net)
    for code, libelle, _ in PASSIF:
        ajouter(code, libelle, SensPoste.PASSIF, etats.passif[code])
    for code, libelle, _, nature in COMPTE_DE_RESULTAT:
        sens = SensPoste.CHARGE if nature == "C" else SensPoste.PRODUIT
        ajouter(code, libelle, sens, etats.resultat[code])
    return tuple(lignes), tuple(sorted(set(etats.comptes_non_couverts)))


def _controler(etats: EtatsFinanciers, soldes: list[SoldeCompte]) -> tuple[ControleCoherence, ...]:
    """Les contrôles inter-états, dans l'ordre où un comptable les fait.

    Le premier est celui de la balance elle-même : si elle ne tient pas, tous les
    autres sont sans objet, et le dire évite de chercher l'erreur dans la liasse
    alors qu'elle est en amont.
    """
    controles: list[ControleCoherence] = []

    debits = sum((s.total_debit for s in soldes), Decimal(0))
    credits = sum((s.total_credit for s in soldes), Decimal(0))
    ecart_balance = debits - credits
    controles.append(
        ControleCoherence(
            code="BALANCE_EQUILIBREE",
            libelle="La balance est équilibrée",
            satisfait=ecart_balance == 0,
            ecart=abs(ecart_balance),
            explication=None
            if ecart_balance == 0
            else (
                f"Débits {debits} ≠ crédits {credits}. L'écart vient de la saisie, "
                "pas de la liasse : les contrôles suivants sont sans objet tant "
                "qu'il n'est pas résorbé."
            ),
        )
    )

    ecart_resultat = etats.resultat_comptable - etats.resultat_par_le_bilan
    controles.append(
        ControleCoherence(
            code="RESULTAT_CONCORDANT",
            libelle="Le résultat du compte de résultat égale celui du bilan",
            satisfait=ecart_resultat == 0,
            ecart=abs(ecart_resultat),
            explication=None
            if ecart_resultat == 0
            else (
                f"Compte de résultat : {etats.resultat_comptable}. "
                f"Bilan : {etats.resultat_par_le_bilan}. Un écart signale "
                "généralement un compte non couvert par le plan de correspondance."
                + (
                    # 4 décembre 2026 : au SMT, la cause la plus fréquente est autre (voir
                    # `etats_smt.py`), et le comptable doit la lire ici, pas la deviner.
                    " Au Système minimal, c'est aussi une écriture de stock qui ne passe "
                    "pas par 603 ou 73."
                    if etats.systeme is SystemeDsf.MINIMAL
                    else ""
                )
            ),
        )
    )

    controles.append(
        ControleCoherence(
            code="TOUS_COMPTES_VENTILES",
            libelle="Tous les comptes mouvementés sont ventilés",
            satisfait=not etats.comptes_non_couverts,
            ecart=Decimal(len(etats.comptes_non_couverts)),
            explication=None
            if not etats.comptes_non_couverts
            else (
                f"{len(etats.comptes_non_couverts)} compte(s) sans poste : "
                f"{', '.join(etats.comptes_non_couverts)}. Leur montant ne figure "
                "nulle part dans la liasse — c'est la cause la plus fréquente d'un "
                "résultat discordant."
            ),
        )
    )

    return tuple(controles)
