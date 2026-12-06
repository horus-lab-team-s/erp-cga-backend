"""Compte rendu de réunion du 6 décembre 2026, point 6 : toutes les entreprises n'ont pas de
compte bancaire. La fiche signalétique le dit, et n'exige alors ni banque ni numéro."""

from app.contextes.portefeuille.domaine.fiche_signaletique import FicheSignaletique


def test_la_banque_est_exigee_par_defaut():
    manquants = FicheSignaletique().manquants()
    assert "la banque de l'entreprise" in manquants
    assert "le numéro de compte bancaire" in manquants


def test_sans_compte_bancaire_la_banque_n_est_plus_exigee():
    manquants = FicheSignaletique(sans_compte_bancaire=True).manquants()
    assert "la banque de l'entreprise" not in manquants
    assert "le numéro de compte bancaire" not in manquants
    # Le reste de la fiche reste exigé.
    assert "la ville du siège" in manquants
