"""Tests de la v0.2 omnicanale : migrations, canaux, apprentissage, intégrations, API, banc d'essai."""

import json
import math
import random
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

import pytest

from curseur import apprentissage, canaux, demo, imports, promotions, simulation, tarification
from curseur.base import SCHEMA, Base
from curseur.integrations import etiquettes
from curseur.integrations.base import publier, synchroniser
from curseur.integrations.woocommerce import WooCommerce
from curseur.serveur import Application, creer_serveur

JOUR = "2026-11-20"


@pytest.fixture(scope="module")
def boutique():
    b = Base()
    demo.charger(b, JOUR)
    return b


@pytest.fixture
def neuve():
    b = Base()
    demo.charger(b, JOUR)
    return b


# --- Migrations ---------------------------------------------------------------

def test_migration_depuis_la_v01(tmp_path):
    chemin = tmp_path / "ancienne.sqlite"
    cx = sqlite3.connect(chemin)
    cx.executescript(SCHEMA)  # schéma de la v0.1, version 0
    cx.execute("INSERT INTO produits (sku, nom, prix) VALUES ('A', 'Café 250 g', 9.9)")
    cx.execute("INSERT INTO ventes (sku, date, quantite, prix_unitaire) VALUES ('A', '2026-11-01', 3, 9.9)")
    cx.commit()
    cx.close()
    b = Base(chemin)
    assert b.version_schema == 2
    assert b.ligne("SELECT canal, quantite FROM ventes") == {"canal": "web", "quantite": 3}
    assert b.produit("A")["contenance"] == 250 and b.produit("A")["unite_contenance"] == "g"
    assert Base(chemin).version_schema == 2  # réouverture : rien n'est rejoué


# --- Canaux -------------------------------------------------------------------

def test_canaux_et_prix(neuve):
    with pytest.raises(ValueError):
        canaux.ajouter(neuve, "Nantes Centre", "Nantes")  # code invalide
    canaux.ajouter(neuve, "nantes", "Magasin Nantes", "magasin", "Ouest", 14)
    assert canaux.prix(neuve, "CAF-ETH-250", "nantes") == canaux.prix(neuve, "CAF-ETH-250", "web")  # prix national
    canaux.fixer_prix(neuve, "CAF-ETH-250", "nantes", 10.49, JOUR)
    assert canaux.prix(neuve, "CAF-ETH-250", "nantes") == 10.49
    ok, prochain = canaux.changement_autorise(neuve, "CAF-ETH-250", "nantes", "2026-11-25")
    assert not ok and prochain == "2026-12-04"
    with pytest.raises(ValueError):
        canaux.desactiver(neuve, "web")


def test_prix_reference_30_jours(neuve):
    sku = "THE-EAR-100"
    canaux.fixer_prix(neuve, sku, "web", 6.99, "2026-11-01")
    canaux.fixer_prix(neuve, sku, "web", 7.99, "2026-11-10")
    assert canaux.prix_reference_30j(neuve, sku, "web", JOUR) == 6.99
    assert canaux.prix_reference_30j(neuve, sku, "web", "2026-12-20") == 7.99  # la baisse a plus de 30 jours


def test_promo_mention_legale(neuve):
    sku = "THE-EAR-100"
    canaux.fixer_prix(neuve, sku, "web", 6.99, "2026-11-01")
    canaux.fixer_prix(neuve, sku, "web", 7.99, "2026-11-10")
    s = promotions.simuler(neuve, sku, 20, 7, JOUR)  # 6,39 € : remise réelle 20 %, mais 8,6 % affichable
    assert s.prix_reference == 6.99 and s.remise_affichable == 8.6 and "Attention" in s.mention_legale
    s = promotions.simuler(neuve, sku, 5, 7, JOUR)  # 7,59 € > 6,99 € : ce n'est pas une réduction légale
    assert "ne l'annoncez pas" in s.mention_legale


# --- Tarification omnicanale ----------------------------------------------------

def test_coherence_magasin_site(boutique):
    params = boutique.parametres()
    for c in ("lyon", "bordeaux", "paris-marais"):
        for r in tarification.recommander_tout(boutique, JOUR, c):
            web = canaux.prix(boutique, r.sku, "web")
            sous_plancher = r.cout is not None and web < r.cout * (1 + params.marge_min)
            if r.changement and not sous_plancher:  # la marge minimale prime sur la cohérence
                assert abs(r.prix_recommande / web - 1) <= params.ecart_max_canaux + 0.005, (c, r.sku)


def test_cadence_etiquetage(neuve):
    reco = next(r for r in tarification.recommander_tout(neuve, JOUR, "lyon") if r.changement)
    tarification.appliquer(neuve, reco, JOUR)
    canaux.fixer_prix(neuve, reco.sku, "web", round(reco.prix_recommande * 1.08, 2), "2026-11-21")
    apres = tarification.recommander(neuve, reco.sku, "2026-11-22", canal="lyon")
    assert not apres.changement and apres.prochain_changement == "2026-11-27"


def test_le_modele_appris_pilote_l_elasticite(boutique):
    r = tarification.recommander(boutique, "CAF-BRE-250", JOUR, canal="web")
    assert r.source_elasticite == "modèle appris" and r.modele["mur"]


# --- Apprentissage --------------------------------------------------------------

def _boutique_synthetique(elasticite: float, jours: int = 200) -> Base:
    """Un produit, un canal, prix qui change toutes les 3 semaines, demande connue."""
    b = Base()
    hasard = random.Random(3)
    debut = date(2026, 1, 1)
    with b.transaction() as cx:
        cx.execute("INSERT INTO produits (sku, nom, categorie, cout, prix, stock) VALUES ('P', 'P', 'C', 4, 10, 999)")
        prix = 10.0
        for j in range(jours):
            jour = debut + timedelta(days=j)
            if j and j % 21 == 0:
                nouveau = 10.0 * hasard.choice([0.85, 0.92, 1.0, 1.08, 1.15])
                cx.execute("INSERT INTO historique_prix (sku, date, ancien, nouveau, canal) VALUES ('P', ?, ?, ?, 'web')",
                           (jour.isoformat(), prix, nouveau))
                prix = nouveau
            lam = 8 * (prix / 10) ** elasticite
            q = sum(1 for _ in range(int(lam * 4)) if hasard.random() < 0.25)  # binomiale ≈ Poisson
            if q:
                cx.execute("INSERT INTO ventes (sku, date, quantite, prix_unitaire, canal) VALUES ('P', ?, ?, ?, 'web')",
                           (jour.isoformat(), q, round(prix, 2)))
        cx.execute("UPDATE produits SET prix = ?", (round(prix, 2),))
    return b


def test_modele_retrouve_l_elasticite():
    b = _boutique_synthetique(-2.0)
    fin = (date(2026, 1, 1) + timedelta(days=199)).isoformat()
    m = apprentissage.modele(b, "P", "web", fin)
    assert m.mur and abs(m.elasticite + 2.0) < 0.4


def test_apprentissage_incremental_identique_au_calcul_complet():
    b = _boutique_synthetique(-1.5)
    milieu, fin = "2026-04-01", "2026-07-15"
    apprentissage._statistiques(b, "P", "web", milieu)               # premier apprentissage
    incremental = apprentissage._statistiques(b, "P", "web", fin)     # puis seulement les jours nouveaux
    complet = apprentissage.Statistiques.vides(incremental.p_ref, incremental.t_ref)
    for jour, prix, q in apprentissage._journees(b, "P", "web", "", fin):  # tout l'historique d'un coup
        complet.ajouter(complet.caracteristiques(prix, jour), math.log(q + 0.5))
    assert incremental.n == complet.n
    assert math.isclose(incremental.yy, complet.yy, rel_tol=1e-12)
    assert all(math.isclose(a, c, rel_tol=1e-12, abs_tol=1e-12) for a, c in zip(incremental.xy, complet.xy))


def test_evaluation_sur_jours_non_vus(boutique):
    e = apprentissage.evaluer_tout(boutique, JOUR)
    assert e and e.unites > 0 and 0 < e.erreur_modele_semaine < 1
    assert e.erreur_modele_semaine < e.erreur_naive_semaine  # le modèle fait mieux que la méthode naïve


def test_exploration_reproductible(boutique):
    m = apprentissage.modele(boutique, "CAF-BRE-250", "web", JOUR)
    a = m.echantillon_elasticite(apprentissage.hasard_reproductible("CAF-BRE-250", "web", JOUR))
    b = m.echantillon_elasticite(apprentissage.hasard_reproductible("CAF-BRE-250", "web", JOUR))
    assert a == b


# --- Imports de caisse ------------------------------------------------------------

def test_import_caisse_ean_et_magasin_auto(neuve):
    ean = neuve.produit("CAF-ETH-250")["ean"]
    contenu = f"Date;Magasin;EAN;Qté;PU\n2026-11-19;Magasin Nantes;{ean};2;9,90\n"
    bilan = imports.importer_ventes(neuve, contenu)
    assert bilan.format == "Export de caisse" and any("nantes" in e for e in bilan.erreurs)
    assert neuve.ligne("SELECT sku, quantite FROM ventes WHERE canal = 'magasin-nantes'") == {"sku": "CAF-ETH-250", "quantite": 2}


# --- Étiquettes -------------------------------------------------------------------

def test_etiquettes(neuve):
    reco = next(r for r in tarification.recommander_tout(neuve, JOUR, "lyon") if r.changement)
    tarification.appliquer(neuve, reco, JOUR)
    liste = etiquettes.changements(neuve, "lyon", JOUR)
    assert [c["sku"] for c in liste] == [reco.sku] and liste[0]["nouveau"] == reco.prix_recommande
    assert reco.nom in etiquettes.fiche_html(neuve, "lyon", JOUR, JOUR)
    csv = etiquettes.fichier_etiquettes_electroniques(neuve, "lyon")
    assert csv.splitlines()[0].startswith("ean;sku;libelle;prix") and "€/kg" in csv


# --- WooCommerce (API simulée) -------------------------------------------------------

def test_woocommerce_adaptateur():
    appels = []

    def faux(methode, chemin, corps):
        appels.append((methode, chemin, corps))
        if chemin.startswith("products?"):
            page = int(urllib.parse.parse_qs(chemin.split("?", 1)[1])["page"][0])
            produits = [{"id": 1, "sku": "A", "name": "Thé 100 g", "regular_price": "7.50", "stock_quantity": 12,
                         "categories": [{"name": "Thé"}]}] if page == 1 else \
                       [{"id": 2, "sku": "B", "name": "Tasse", "regular_price": "16.90", "categories": []}]
            return produits, {"X-WP-TotalPages": "2"}
        if chemin.startswith("orders?"):
            return [{"date_created": "2026-11-18T10:00:00", "billing": {"email": "client@exemple.fr"},
                     "line_items": [{"sku": "A", "quantity": 2, "subtotal": "15.00", "total": "12.00"}]}], {}
        if chemin == "products/batch":
            return {"update": [{"id": u["id"]} for u in corps["update"]]}, {}
        raise AssertionError(chemin)

    b = Base()
    boutique = WooCommerce(appel=faux)
    bilan = synchroniser(b, boutique, "2026-11-01")
    assert bilan.produits == 2 and bilan.ventes == 1
    assert b.ligne("SELECT quantite, prix_unitaire, promo FROM ventes") == {"quantite": 2, "prix_unitaire": 6.0, "promo": 1}
    assert "client@exemple.fr" not in "\n".join(b.cx.iterdump())
    canaux.fixer_prix(b, "A", "web", 7.99, "2026-11-20")
    assert publier(b, boutique).prix_publies == 2
    assert {"id": 1, "regular_price": "7.99"} in appels[-1][2]["update"]


def test_woocommerce_exige_https():
    with pytest.raises(ValueError, match="https"):
        WooCommerce(url="http://boutique.fr", cle="ck", secret="cs")


# --- API d'intégration v1 --------------------------------------------------------------

@pytest.fixture
def serveur(tmp_path):
    base = Base(tmp_path / "t.sqlite")
    demo.charger(base, JOUR)
    app = Application(base, tmp_path / "r", aujourd_hui=lambda: JOUR)
    srv, jeton = creer_serveur(app, port=0)
    port = srv.server_address[1]
    srv.server_close()
    srv, jeton = creer_serveur(app, port=port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}", jeton, base
    srv.shutdown()


def appel(url, methode="GET", corps=None, entetes=None):
    req = urllib.request.Request(url, method=methode, data=json.dumps(corps).encode() if corps is not None else None,
                                 headers={"Content-Type": "application/json", **(entetes or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_api_integration(serveur):
    url, jeton, base = serveur
    assert appel(url + "/api/v1/prix")[0] == 401
    assert appel(url + "/api/v1/prix", entetes={"Authorization": "Bearer cur_faux"})[0] == 401
    code, r = appel(url + "/api/integration/cles", "POST", {"nom": "Caisse"}, {"X-Curseur-Jeton": jeton})
    cle = r["cle"]
    assert code == 200 and cle.startswith("cur_")
    assert cle not in "\n".join(base.cx.iterdump())  # seule l'empreinte est stockée
    auth = {"Authorization": f"Bearer {cle}"}
    code, r = appel(url + "/api/v1/ventes", "POST", {"ventes": [
        {"sku": "CAF-ETH-250", "date": JOUR, "quantite": 4, "prix_unitaire": 9.9, "canal": "lyon"},
        {"sku": "CAF-ETH-250", "date": JOUR, "quantite": 1, "prix_unitaire": 9.9, "canal": "inconnu"}]}, auth)
    assert code == 200 and r["acceptees"] == 1 and r["refusees"] == 1
    assert appel(url + "/api/v1/stocks", "POST", {"stocks": [{"sku": "CAF-ETH-250", "stock": 77}]}, auth)[1]["mis_a_jour"] == 1
    assert base.produit("CAF-ETH-250")["stock"] == 77
    code, r = appel(url + "/api/v1/prix?canal=paris-marais", entetes=auth)
    assert code == 200 and r["prix"]["CAF-ETH-250"] > 0
    code, r = appel(url + "/api/v1/recommandations?canal=web", entetes=auth)
    assert code == 200 and r["recommandations"]
    # L'interface reste protégée par le jeton de session, pas par la clé d'intégration
    assert appel(url + "/api/canaux", entetes=auth)[0] == 403


def test_pages_omnicanales(serveur):
    url, jeton, _ = serveur
    h = {"X-Curseur-Jeton": jeton}
    assert {c["code"] for c in appel(url + "/api/canaux", entetes=h)[1]} >= {"web", "lyon", "paris-marais"}
    code, produit = appel(url + "/api/produits/CAF-ETH-250", entetes=h)
    assert code == 200 and len(produit["canaux"]) == 4
    assert appel(url + "/api/produits?canal=lyon", entetes=h)[0] == 200
    assert appel(url + "/api/produits?canal=nulle-part", entetes=h)[0] == 400
    precision = appel(url + "/api/modele/precision", entetes=h)[1]
    assert precision["erreur_modele_semaine"] > 0
    with urllib.request.urlopen(f"{url}/etiquettes/lyon.html?jeton={jeton}") as r:
        assert b"tiquettes" in r.read()


# --- Banc d'essai -------------------------------------------------------------------------

def test_banc_essai_sans_violation():
    r = simulation.lancer(semaines=3)
    assert r.violations == []
    assert r.curseur.changements > 0 and r.temoin.changements == 0
    assert r.curseur.marge > 0 and r.temoin.marge > 0
