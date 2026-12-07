"""L'échéance de la DSF suit le centre de rattachement, aux dates du CGI 2026.

7 décembre 2026 : le référentiel portait `DSF_DELAI_JOURS_APRES_CLOTURE` = 75 jours,
qui donnait le 16 mars. Le CGI 2026 (art. 18 (1) et C 44 (3)) fixe des dates : 15 mars
(DGE), 15 avril (CIME et centres spécialisés), 15 mai (centres de fiscalité locale).
Le paramètre est retiré, et le catalogue n'a plus de repli en jours.
"""

from datetime import date

import pytest

from app.contextes.obligations.adaptateurs.sortant.catalogue_obligations import (
    CATALOGUE_OBLIGATIONS,
)
from app.contextes.obligations.domaine.echeances import (
    Periodicite,
    TypeObligation,
    calculer_echeance,
)
from app.contextes.portefeuille.contrats import CentreRattachement
from app.contextes.referentiel.api import parametres_communs
from app.contextes.transverse.contrats import Portail

DSF = next(t for t in CATALOGUE_OBLIGATIONS if t.code == "DSF")


@pytest.mark.parametrize(
    ("centre", "attendu"),
    [
        (CentreRattachement.DGE, date(2027, 3, 15)),
        (CentreRattachement.CIME, date(2027, 4, 15)),
        (CentreRattachement.CDI, date(2027, 5, 15)),
    ],
)
def test_la_dsf_2026_tombe_a_la_date_de_son_centre(centre, attendu):
    assert (
        calculer_echeance(
            DSF,
            fin_de_periode=date(2026, 12, 31),
            centre=centre,
            cloture_exercice=date(2026, 12, 31),
        )
        == attendu
    )


def test_chaque_centre_a_sa_date_et_aucun_delai_en_jours_ne_subsiste():
    assert set(DSF.date_civile_par_centre) == set(CentreRattachement)
    assert DSF.delai_jours_apres_cloture is None
    assert not DSF.decalage_par_centre


def test_le_parametre_des_75_jours_a_quitte_le_referentiel():
    assert "DSF_DELAI_JOURS_APRES_CLOTURE" not in {p.code for p in parametres_communs()}


def test_un_centre_absent_de_la_table_est_une_erreur_pas_un_repli():
    partielle = TypeObligation(
        code="DSF",
        portail=Portail.DGI_TELEDECLARATION,
        libelle="Déclaration statistique et fiscale",
        periodicite=Periodicite.ANNUELLE_EXERCICE,
        delai_jours_apres_cloture=75,
        date_civile_par_centre={CentreRattachement.DGE: (3, 15)},
    )
    with pytest.raises(ValueError, match="aucune échéance connue"):
        calculer_echeance(
            partielle,
            fin_de_periode=date(2026, 12, 31),
            centre=CentreRattachement.CDI,
            cloture_exercice=date(2026, 12, 31),
        )


def test_une_obligation_d_exercice_sans_date_ni_delai_est_refusee():
    with pytest.raises(ValueError, match="dates par centre ou son délai"):
        TypeObligation(
            code="X",
            portail=Portail.DGI_TELEDECLARATION,
            libelle="Obligation incomplète",
            periodicite=Periodicite.ANNUELLE_EXERCICE,
        )
