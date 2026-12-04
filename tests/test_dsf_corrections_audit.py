"""Les défauts de la DSF relevés à l'audit, corrigés le 4 décembre 2026.

⚠️ CE QUI EST GARDÉ
* la liasse SMT (IGS) sort du même calcul que le fichier officiel : une perte reportée
  (1291), un résultat antérieur (13) ou un compte 851/871 ne la bloquent plus ;
* les comptes courts du plan par défaut (11, 21, 23, 28) ont leur ligne au modèle Normal ;
* une version préparée avec les avantages du centre ne se valide ni ne se constate
  déposée après l'échéance : elle se prépare à nouveau, sans l'abattement ;
* « Ma DSF » dit la dispense de l'IGS sous le seuil, ne demande alors aucune pièce, et
  donne l'échéance de dépôt ;
* un seul choix du système (le régime à la clôture), et un régime introuvable répond
  409 avec un message, jamais 500.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal as D

import pytest

from app.contextes.cloture.api import SystemeDsf, assembler_les_etats
from app.contextes.cloture.application.dsf import (
    DSFNonPreparable,
    constater_le_depot_de_la_dsf,
    valider_la_dsf,
)
from app.contextes.cloture.domaine.etats_dgi import etablir_les_etats_dgi
from app.contextes.comptabilite.api import SoldeCompte
from app.contextes.portefeuille.api import StatutIntrouvable
from app.contextes.transverse.api import NIU_DEMO, JournalAuditMemoire, PortailManuel
from tests.conftest import exige_postgresql, ouvrir_une_session
from tests.test_dsf import _liasse, _preparee


def _balance(soldes: dict[str, int]) -> list[SoldeCompte]:
    return [
        SoldeCompte(
            compte=c,
            total_debit=D(max(s, 0)),
            total_credit=D(max(-s, 0)),
        )
        for c, s in soldes.items()
    ]


# ══ 1 · La liasse SMT sort du calcul du modèle officiel ═══════════════════════════
class TestLaLiasseSmt:
    def test_une_perte_reportee_ne_fait_plus_echouer_la_concordance(self):
        """1291 débiteur : la valeur absolue la portait en ressource, et la DSF répondait 409."""
        ouverture = {"101": -1_000_000, "1291": 400_000, "521": 600_000}
        cloture = dict(ouverture) | {"701": -500_000, "601": 200_000, "521": 900_000}
        etats = assembler_les_etats(
            _balance(cloture),
            SystemeDsf.MINIMAL,
            ouverture={c: D(s) for c, s in ouverture.items()},
        )

        assert etats.coherent, etats.controles
        assert etats.resultat_comptable == D(300_000)
        assert etats.resultat_par_le_bilan == D(300_000)
        exploitant = next(lg for lg in etats.lignes if "1291" in lg.comptes)
        assert exploitant.montant == D(600_000)  # 1 000 000 de capital moins la perte

    def test_le_resultat_anterieur_et_les_comptes_85_87_ont_leur_ligne(self):
        """2e exercice d'un dossier IGS : le 13 des à-nouveaux n'avait aucune ligne."""
        ouverture = {"101": -1_000_000, "13": -300_000, "521": 1_300_000}
        cloture = dict(ouverture) | {
            "701": -800_000,
            "601": 300_000,
            "851": 20_000,
            "871": 10_000,
            "521": 1_770_000,
        }
        etats = assembler_les_etats(
            _balance(cloture),
            SystemeDsf.MINIMAL,
            ouverture={c: D(s) for c, s in ouverture.items()},
        )

        assert etats.comptes_non_couverts == ()
        assert etats.coherent, etats.controles
        assert etats.resultat_comptable == D(470_000)

    def test_l_ecran_et_le_fichier_disent_la_meme_chose(self):
        from app.contextes.cloture.domaine.etats_smt import etablir_les_etats_smt

        ouverture = {"101": -1_000_000, "311": 200_000, "411": 50_000, "521": 750_000}
        cloture = dict(ouverture) | {
            "311": 260_000,
            "6031": -60_000,
            "411": 120_000,
            "701": -900_000,
            "601": 500_000,
            "622": 60_000,
            "401": -80_000,
        }
        cloture["521"] = -sum(v for k, v in cloture.items() if k != "521")
        smt = etablir_les_etats_smt(
            {c: D(s) for c, s in cloture.items()}, ouverture={c: D(s) for c, s in ouverture.items()}
        )
        etats = assembler_les_etats(
            _balance(cloture), SystemeDsf.MINIMAL, ouverture={c: D(s) for c, s in ouverture.items()}
        )

        assert etats.coherent, etats.controles
        assert etats.total_actif == smt.total_actif
        assert etats.resultat_comptable == smt.resultat_g
        assert {lg.montant for lg in etats.lignes if lg.libelle.startswith("Recettes sur")} == {
            smt.resultat["recettes_ventes"]
        }


# ══ 2 · Les comptes courts du plan par défaut, au modèle Normal ═══════════════════
class TestLesComptesCourtsDuPlanParDefaut:
    SOLDES = {
        "101": -5_000_000,
        "11": -500_000,
        "21": 300_000,
        "23": 2_000_000,
        "24": 1_000_000,
        "28": -600_000,
        "701": -1_000_000,
        "601": 400_000,
    }

    def _soldes(self) -> dict[str, D]:
        soldes = {c: D(s) for c, s in self.SOLDES.items()}
        soldes["521"] = -sum(soldes.values())
        return soldes

    def test_chaque_compte_court_a_sa_ligne(self):
        etats = etablir_les_etats_dgi(self._soldes())

        assert etats.comptes_non_couverts == ()
        assert etats.passif["CG"] == D(500_000)  # 11 : les autres réserves, comme 118
        assert etats.actif["AH"].brut == D(300_000)  # 21 : comme 218
        assert etats.actif["AK"].brut == D(2_000_000)  # 23 : comme 231 et 232
        # 28 : plusieurs immobilisations, il va à la plus importante, et c'est dit.
        assert etats.actif["AK"].amortissements == D(600_000)
        assert any("28" in a and "AK" in a for a in etats.avertissements)
        assert etats.equilibre

    def test_la_regle_miroir_couvre_les_comptes_courts(self):
        soldes = {"21": D(300_000), "281": D(-100_000), "23": D(900_000), "283": D(-200_000)}
        soldes["101"] = -sum(soldes.values())
        etats = etablir_les_etats_dgi(soldes)

        assert etats.comptes_non_couverts == ()
        assert etats.actif["AH"].amortissements == D(100_000)
        assert etats.actif["AK"].amortissements == D(200_000)

    def test_la_liasse_normale_est_coherente(self):
        etats = assembler_les_etats(
            [
                SoldeCompte(compte=c, total_debit=max(s, D(0)), total_credit=max(-s, D(0)))
                for c, s in self._soldes().items()
            ],
            SystemeDsf.NORMAL,
        )

        assert etats.comptes_non_couverts == ()
        assert etats.coherent, etats.controles


# ══ 3 · Les avantages du centre perdus après l'échéance (CGI art. 119 (2)) ════════
ECHEANCE = date(2026, 5, 15)


class TestLAbattementApresLEcheance:
    def test_la_validation_tardive_est_refusee(self):
        with pytest.raises(DSFNonPreparable, match="119"):
            valider_la_dsf(
                _preparee(), par="a.bouba", a_l_instant=datetime(2026, 5, 20), echeance=ECHEANCE
            )

    def test_dans_les_delais_ou_sans_avantage_elle_passe(self):
        dans_les_delais = valider_la_dsf(
            _preparee(), par="a.bouba", a_l_instant=datetime(2026, 5, 10), echeance=ECHEANCE
        )
        sans_avantage = valider_la_dsf(
            _preparee(_liasse(droit_cga={"ouvert": False, "motif": "non adhérent."})),
            par="a.bouba",
            a_l_instant=datetime(2026, 5, 20),
            echeance=ECHEANCE,
        )
        assert dans_les_delais.validee_par == sans_avantage.validee_par == "a.bouba"

    def test_le_depot_tardif_n_est_pas_consigne_sur_une_version_avec_abattement(self):
        validee = valider_la_dsf(
            _preparee(), par="a.bouba", a_l_instant=datetime(2026, 5, 10), echeance=ECHEANCE
        )
        portail = PortailManuel()

        with pytest.raises(DSFNonPreparable, match="nouvelle version"):
            constater_le_depot_de_la_dsf(
                validee,
                numero="DGI-2026-DSF-777",
                depose_le=datetime(2026, 5, 18, 9, 0),
                piece=None,
                par="a.bouba",
                portail=portail,
                journal=JournalAuditMemoire(),
                a_l_instant=datetime(2026, 5, 19),
                echeance=ECHEANCE,
            )
        assert portail.tous() == []

        deposee, _ = constater_le_depot_de_la_dsf(
            validee,
            numero="DGI-2026-DSF-777",
            depose_le=datetime(2026, 5, 14, 9, 0),
            piece=None,
            par="a.bouba",
            portail=portail,
            journal=JournalAuditMemoire(),
            a_l_instant=datetime(2026, 5, 19),
            echeance=ECHEANCE,
        )
        assert deposee.numero_accuse == "DGI-2026-DSF-777"


# ══ 4, 5, 6 · Par les routes ══════════════════════════════════════════════════════
NGUEMA = NIU_DEMO["NGUEMA"]
BATIMENT = NIU_DEMO["BATIMENT"]
ADHERENT_NGUEMA = "s.nguema@nguemaconseil.cm"
REVISEUR = "a.bouba@cga-brcg.cm"


@exige_postgresql
class TestParLesRoutes:
    def test_ma_dsf_donne_l_echeance(self, plateforme):
        client = plateforme
        ouvrir_une_session(client, ADHERENT_NGUEMA)
        (dernier, *_) = client.get(f"/cloture/dossiers/{NGUEMA}/ma-dsf").json()["exercices"]

        assert dernier["exercice"] == "2025"
        assert dernier["echeance"] == "2026-05-15"  # CFLP (CDI) : 15 mai
        assert dernier["dispensee"] is False and dernier["pieces"]

    def test_ma_dsf_dit_la_dispense_et_ne_demande_rien(self, plateforme, monkeypatch):
        from app.contextes.obligations import api as obligations

        monkeypatch.setattr(
            obligations,
            "dispense_de_dsf",
            lambda dossier, exercice: (lambda t, debut, fin: t.code == "DSF"),
        )
        client = plateforme
        ouvrir_une_session(client, ADHERENT_NGUEMA)
        (dernier, *_) = client.get(f"/cloture/dossiers/{NGUEMA}/ma-dsf").json()["exercices"]

        assert dernier["dispensee"] is True
        assert "C 44" in dernier["motif_dispense"]
        assert dernier["pieces"] == [] and dernier["a_fournir"] == 0
        verse = client.post(
            f"/cloture/dossiers/{NGUEMA}/ma-dsf/2025/pieces/1",
            files={"fichier": ("visa.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
        )
        assert verse.status_code == 409 and "dispens" in verse.text

    def test_un_regime_introuvable_repond_409_et_non_500(self, plateforme, monkeypatch):
        from app.contextes.portefeuille.api import Entreprise

        def introuvable(self, a_la_date):
            raise StatutIntrouvable(f"{self.niu} : aucun régime connu au {a_la_date}.")

        monkeypatch.setattr(Entreprise, "regime_au", introuvable)
        client = plateforme
        ouvrir_une_session(client, REVISEUR)

        for url in (
            f"/cloture/dossiers/{BATIMENT}/liasse/2025",
            f"/cloture/dossiers/{NGUEMA}/dsf/2025/format-dgi",
            f"/cloture/dossiers/{NGUEMA}/dsf/2025/pieces-jointes",
        ):
            reponse = client.get(url)
            assert reponse.status_code == 409, (url, reponse.text)
            assert "régime fiscal" in reponse.json()["detail"], url

    def test_un_seul_choix_du_systeme(self, plateforme, monkeypatch):
        """Un régime ni REEL ni IGS : la liasse et le fichier DGI disent tous deux Normal."""
        from app.contextes.portefeuille.api import Entreprise

        monkeypatch.setattr(Entreprise, "regime_au", lambda self, a_la_date: "AUTRE")
        client = plateforme
        ouvrir_une_session(client, REVISEUR)

        liasse = client.get(f"/cloture/dossiers/{BATIMENT}/liasse/2025").json()
        fichier = client.get(f"/cloture/dossiers/{BATIMENT}/dsf/2025/format-dgi").json()

        assert liasse["systeme"] == "NORMAL"
        assert fichier["nom_du_fichier"] != "DSF_SMT_VEROUILLE-09-03-2021.xlsx"
