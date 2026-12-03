"""Tests du moteur de pricing. Données fictives, aucun appel réseau."""

import pytest

from curseur import alertes, demande, demo, marche, promotions, tarification
from curseur.base import Base

JOUR = "2026-11-20"


@pytest.fixture
def boutique():
    b = Base()
    demo.charger(b, JOUR)
    return b


@pytest.fixture
def vide():
    return Base()


def ajouter_produit(b, sku="P1", prix=10.0, cout=4.0, stock=100, categorie="X"):
    with b.transaction() as cx:
        cx.execute("INSERT INTO produits (sku, nom, categorie, cout, prix, stock) VALUES (?, ?, ?, ?, ?, ?)",
                   (sku, f"Produit {sku}", categorie, cout, prix, stock))


def ajouter_ventes(b, sku, jours, quantite, prix, fin=JOUR, promo=0):
    from datetime import date, timedelta
    with b.transaction() as cx:
        for j in range(jours):
            d = (date.fromisoformat(fin) - timedelta(days=j)).isoformat()
            cx.execute("INSERT OR REPLACE INTO ventes (sku, date, quantite, prix_unitaire, promo) VALUES (?, ?, ?, ?, ?)",
                       (sku, d, quantite, prix, promo))


# --- Paramètres -------------------------------------------------------------

def test_parametres_par_defaut_et_validation(vide):
    p = vide.parametres()
    assert p.marge_min == 0.25 and not p.mode_auto
    with pytest.raises(ValueError):
        vide.enregistrer_parametres({"variation_max": 0.9})
    assert vide.enregistrer_parametres({"marge_min": 0.4}).marge_min == 0.4
    assert vide.parametres().marge_min == 0.4


# --- Marché -----------------------------------------------------------------

def test_fourchette_et_position(vide):
    ajouter_produit(vide, prix=15.0)
    with vide.transaction() as cx:
        for c, prix in (("A", 10.0), ("B", 12.0), ("C", 14.0), ("D", 16.0)):
            cx.execute("INSERT INTO prix_concurrents (sku, concurrent, prix, date) VALUES ('P1', ?, ?, ?)", (c, prix, JOUR))
    m = marche.analyser(vide, "P1", JOUR)
    assert m.fourchette == (11.5, 14.5) and m.mediane == 13.0
    assert m.position == "plus cher que le marché"


def test_vieux_prix_concurrent_ignore(vide):
    ajouter_produit(vide)
    with vide.transaction() as cx:
        cx.execute("INSERT INTO prix_concurrents (sku, concurrent, prix, date) VALUES ('P1', 'A', 9, '2026-01-01')")
    assert marche.analyser(vide, "P1", JOUR).nb_concurrents == 0


# --- Demande ----------------------------------------------------------------

def test_elasticite_retrouvee_sur_donnees_simulees(boutique):
    """Sur la démo, les élasticités estimées doivent rester proches des « vraies » (erreur moyenne < 0,6)."""
    erreurs = []
    for sku, *_, vraie in demo.CATALOGUE:
        p = boutique.produit(sku)
        e = demande.elasticite(boutique, sku, p["categorie"])
        erreurs.append(abs(e.valeur - vraie))
        assert demande.ELASTICITE_MIN <= e.valeur <= demande.ELASTICITE_MAX
    assert sum(erreurs) / len(erreurs) < 0.6


def test_elasticite_par_defaut_sans_historique(vide):
    ajouter_produit(vide)
    e = demande.elasticite(vide, "P1", "X", -1.5)
    assert (e.valeur, e.source) == (-1.5, "défaut")


def test_velocite_et_couverture(vide):
    ajouter_produit(vide, stock=20)
    ajouter_ventes(vide, "P1", 40, 2, 10.0)
    ajouter_ventes(vide, "P1", 7, 6, 10.0)  # la dernière semaine s'emballe
    d = demande.analyser(vide, "P1", JOUR)
    assert d.velocite == 3.0
    assert d.couverture_jours == pytest.approx(20 / 6, abs=0.1)


# --- Recommandations --------------------------------------------------------

def test_garde_fous_toujours_respectes(boutique):
    params = boutique.parametres()
    for r in tarification.recommander_tout(boutique, JOUR):
        p = boutique.produit(r.sku)
        plancher = p["cout"] * (1 + params.marge_min)
        assert r.prix_recommande >= plancher - 0.01, r.sku
        if r.prix_actuel >= plancher:  # hors remontée forcée sous le plancher
            assert abs(r.variation) <= params.variation_max * 100 + 0.01, r.sku
        assert r.raisons


def test_marge_sous_plancher_remontee(boutique):
    r = tarification.recommander(boutique, demo.SOUS_MARGE, JOUR)
    assert r.prix_recommande >= boutique.produit(demo.SOUS_MARGE)["cout"] * 1.25
    assert "marge minimale" in r.raisons[0]


def test_pas_de_baisse_en_rupture(boutique):
    r = tarification.recommander(boutique, demo.RUPTURE, JOUR)
    assert r.prix_recommande >= r.prix_actuel
    assert any("Stock bas" in x for x in r.raisons)


def test_pas_de_hausse_en_surstock(boutique):
    r = tarification.recommander(boutique, demo.SURSTOCK, JOUR)
    assert r.prix_recommande <= r.prix_actuel


def test_prix_psychologiques(boutique):
    for r in tarification.recommander_tout(boutique, JOUR):
        centimes = round(r.prix_recommande * 100) % 100
        assert centimes in (49, 99) or centimes % 10 == 0 or r.prix_recommande == r.prix_actuel \
            or r.sku == demo.SOUS_MARGE, (r.sku, r.prix_recommande)


def test_bornes_manuelles(vide):
    ajouter_produit(vide, prix=10.0, cout=2.0)
    ajouter_ventes(vide, "P1", 60, 5, 10.0)
    with vide.transaction() as cx:
        cx.execute("UPDATE produits SET prix_max = 10.20 WHERE sku = 'P1'")
    assert tarification.recommander(vide, "P1", JOUR).prix_recommande <= 10.20


def test_appliquer_garde_un_historique(boutique):
    r = next(x for x in tarification.recommander_tout(boutique, JOUR) if x.changement)
    assert tarification.appliquer(boutique, r, JOUR)
    assert boutique.produit(r.sku)["prix"] == r.prix_recommande
    h = boutique.ligne("SELECT * FROM historique_prix WHERE sku = ? ORDER BY id DESC", r.sku)
    assert (h["ancien"], h["nouveau"]) == (r.prix_actuel, r.prix_recommande)


# --- Promotions -------------------------------------------------------------

def test_promo_sous_le_cout_a_eviter(vide):
    ajouter_produit(vide, prix=10.0, cout=8.0)
    ajouter_ventes(vide, "P1", 60, 5, 10.0)
    s = promotions.simuler(vide, "P1", 30, 7, JOUR)
    assert s.verdict == "à éviter" and "sous le coût" in s.explication


def test_promo_seuil_de_rentabilite(vide):
    ajouter_produit(vide, prix=10.0, cout=6.0)
    ajouter_ventes(vide, "P1", 60, 5, 10.0)
    s = promotions.simuler(vide, "P1", 20, 7, JOUR)
    # marge 4 € → 2 € : il faut doubler les ventes
    assert s.hausse_necessaire == 100.0


def test_promo_stock_insuffisant(boutique):
    s = promotions.simuler(boutique, demo.RUPTURE, 30, 7, JOUR)
    assert s.verdict == "à éviter" and "Stock insuffisant" in s.explication


def test_effet_des_promos_passees(boutique):
    effet = promotions.mesurer_promos_passees(boutique, "CAF-BRE-250")
    assert effet is not None and effet.hausse_ventes > 20


# --- Alertes ----------------------------------------------------------------

def test_alertes_de_la_demo(boutique):
    types = {(a["type"].split("_")[0], a["sku"]) for a in alertes.detecter(boutique, JOUR)}
    assert ("rupture", demo.RUPTURE) in types
    assert ("marge", demo.SOUS_MARGE) in types
    assert ("concurrent", demo.BAISSE_CONCURRENT) in types
    assert ("demande", demo.PIC) in types


def test_alertes_sans_doublon(boutique):
    assert alertes.detecter(boutique, JOUR)
    assert alertes.detecter(boutique, JOUR) == []
