"""Imports, exports, connecteurs, rapports, application web et sécurité. Aucun appel réseau externe."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from curseur import connecteurs, demo, imports, rapports
from curseur.base import Base
from curseur.connecteurs import api, scraping
from curseur.serveur import Application, creer_serveur

JOUR = "2026-11-20"

SHOPIFY_PRODUITS = """Handle,Title,Variant SKU,Variant Price,Cost per item,Variant Inventory Qty,Type
cafe-ethiopie,Café Éthiopie 250 g,ETH-250,9.90,4.10,40,Café
cafe-ethiopie,,ETH-1KG,32.00,14.00,8,Café
"""

SHOPIFY_COMMANDES = """Name,Email,Billing Name,Billing Phone,Created at,Lineitem quantity,Lineitem name,Lineitem price,Lineitem sku,Lineitem discount
#1001,alice@exemple.fr,Alice Martin,0612345678,2026-11-18 10:12:00 +0100,2,Café Éthiopie,9.90,ETH-250,0
#1002,bob@exemple.fr,Bob Durand,0698765432,2026-11-18 15:40:00 +0100,1,Café Éthiopie,9.90,ETH-250,0
#1003,chloe@exemple.fr,Chloé Petit,0601020304,2026-11-19 09:01:00 +0100,2,Café Éthiopie,9.90,ETH-250,3.96
#1003,chloe@exemple.fr,Chloé Petit,0601020304,2026-11-19 09:01:00 +0100,1,Livraison,4.90,,0
"""


# --- Imports / exports ------------------------------------------------------

def test_import_shopify_produits():
    b = Base()
    bilan = imports.importer_produits(b, SHOPIFY_PRODUITS)
    assert bilan.format == "Shopify" and bilan.ajoutes == 2
    p = b.produit("ETH-1KG")
    assert p["nom"] == "Café Éthiopie 250 g" and p["cout"] == 14.0 and p["stock"] == 8 and p["handle"] == "cafe-ethiopie"
    assert imports.importer_produits(b, SHOPIFY_PRODUITS).mis_a_jour == 2


def test_import_commandes_sans_donnees_personnelles():
    b = Base()
    imports.importer_produits(b, SHOPIFY_PRODUITS)
    bilan = imports.importer_ventes(b, SHOPIFY_COMMANDES)
    assert bilan.format == "Shopify (commandes)" and bilan.ignores == 1  # la ligne de livraison
    ventes = b.lignes("SELECT * FROM ventes ORDER BY date, promo")
    assert [(v["date"], v["quantite"], v["prix_unitaire"], v["promo"]) for v in ventes] == [
        ("2026-11-18", 3, 9.9, 0), ("2026-11-19", 2, 7.92, 1)]
    # Aucune donnée personnelle n'est arrivée dans la base
    contenu = "\n".join(b.cx.iterdump())
    for donnee in ("alice", "Martin", "0612345678", "Chloé", "#1001"):
        assert donnee not in contenu


def test_import_csv_point_virgule_et_virgule_decimale():
    b = Base()
    imports.importer_produits(b, "sku;nom;categorie;cout;prix;stock\nA1;Thé;Thé;2,40;7,50;30\n")
    assert b.produit("A1")["prix"] == 7.5
    bilan = imports.importer_concurrents(b, "concurrent;sku;prix;date\nX;A1;6,90 €;19/11/2026\n")
    assert bilan.ajoutes == 1 and b.ligne("SELECT date, prix FROM prix_concurrents") == {"date": "2026-11-19", "prix": 6.9}


def test_import_format_inconnu():
    with pytest.raises(ValueError, match="non reconnu"):
        imports.importer_produits(Base(), "a,b\n1,2\n")


def test_exports():
    b = Base()
    imports.importer_produits(b, SHOPIFY_PRODUITS)
    assert imports.exporter_prix(b, "shopify").splitlines()[1].startswith("cafe-ethiopie,")
    assert "ETH-250,9.90" in imports.exporter_prix(b, "woocommerce")
    with pytest.raises(ValueError):
        imports.exporter_prix(b, "inconnu")


# --- Connecteurs (réseau simulé) ---------------------------------------------

PAGE = """<html><head><script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Café","offers":{"@type":"Offer","price":"10.40","priceCurrency":"EUR"}}]}
</script></head></html>"""


def faux_web(pages):
    def telecharger(url, entetes=None):
        if url not in pages:
            raise OSError("introuvable")
        return pages[url]
    return telecharger


def test_scraping_respecte_robots_txt():
    web = faux_web({"https://a.fr/robots.txt": "User-agent: *\nDisallow: /prive/\n",
                    "https://a.fr/p/1": PAGE, "https://a.fr/prive/2": PAGE})
    config = {"concurrent": "A", "pages": [{"sku": "S1", "url": "https://a.fr/p/1"}, {"sku": "S2", "url": "https://a.fr/prive/2"}]}
    resultats = list(scraping.collecter(config, web, pause=0))
    assert resultats[0] == ("S1", 10.4, None)
    assert resultats[1][1] is None and "robots.txt" in resultats[1][2]


def test_scraping_extraction_meta_et_motif():
    assert scraping.extraire_prix('<span itemprop="price" content="12.5">') == 12.5
    assert scraping.extraire_prix('<div class="prix">Prix : 1 234,90 €</div>', r"Prix : ([\d\s,]+)") == 1234.9
    assert scraping.extraire_prix("<p>rien</p>") is None


def test_api_et_secrets(monkeypatch):
    monkeypatch.setenv("CLE_TEST", "secret")
    vus = []

    def appel(url, entetes=None):
        vus.append(entetes)
        return json.dumps({"data": {"price": "8.90"}})
    config = {"concurrent": "B", "url": "https://api.exemple.fr/p?ref={sku}", "chemin_prix": "data.price",
              "entetes": {"Authorization": "Bearer ${CLE_TEST}"}, "skus": ["S1"]}
    api.valider(config)
    assert list(api.collecter(config, appel)) == [("S1", 8.9, None)]
    assert vus[0]["Authorization"] == "Bearer secret"


def test_api_refuse_cle_en_clair_et_http():
    base = {"concurrent": "B", "url": "https://x.fr/{sku}", "chemin_prix": "p", "skus": ["S"]}
    with pytest.raises(ValueError, match="clé"):
        api.valider({**base, "entetes": {"Authorization": "Bearer abcdefghijklmnopqrstuvwxyz"}})
    with pytest.raises(ValueError, match="https"):
        api.valider({**base, "url": "http://x.fr/{sku}"})


def test_collecte_enregistre_les_prix():
    b = Base()
    connecteurs.ajouter_source(b, "scraping", "A", {"concurrent": "A", "pages": [{"sku": "S1", "url": "https://a.fr/p/1"}]})
    bilan = connecteurs.collecter(b, JOUR, faux_web({"https://a.fr/p/1": PAGE}), pause=0)
    assert bilan.trouves == 1 and b.ligne("SELECT prix FROM prix_concurrents")["prix"] == 10.4


# --- Rapport ----------------------------------------------------------------

def test_rapport_hebdomadaire():
    b = Base()
    demo.charger(b, JOUR)
    r = rapports.construire(b, JOUR)
    assert r.ca > 0 and r.unites > 0 and len(r.top) == 5 and 1 <= len(r.actions) <= 3
    html = rapports.en_html(r, "<script>x</script>")
    assert html.startswith("<!DOCTYPE html>") and "<script>x</script>" not in html


# --- Application et sécurité HTTP --------------------------------------------

@pytest.fixture
def serveur(tmp_path):
    base = Base(tmp_path / "test.sqlite")
    app = Application(base, tmp_path / "rapports", aujourd_hui=lambda: JOUR)
    srv, jeton = creer_serveur(app, port=0)
    port = srv.server_address[1]
    srv.server_close()
    srv, jeton = creer_serveur(app, port=port)  # recréé pour que le port soit dans la liste des hôtes autorisés
    fil = threading.Thread(target=srv.serve_forever, daemon=True)
    fil.start()
    yield f"http://127.0.0.1:{port}", jeton, base
    srv.shutdown()


def appeler(url, methode="GET", corps=None, jeton=None, entetes=None):
    donnees = json.dumps(corps).encode() if corps is not None else None
    req = urllib.request.Request(url, data=donnees, method=methode, headers={
        **({"X-Curseur-Jeton": jeton} if jeton else {}), "Content-Type": "application/json", **(entetes or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_parcours_complet(serveur):
    url, jeton, base = serveur
    code, page, entetes = appeler(url + "/")
    assert code == 200 and jeton.encode() in page and "frame-ancestors 'none'" in entetes["Content-Security-Policy"]
    assert json.loads(appeler(url + "/api/accueil", jeton=jeton)[1])["vide"] is True

    assert appeler(url + "/api/demo", "POST", {}, jeton)[0] == 200
    produits = json.loads(appeler(url + "/api/produits", jeton=jeton)[1])
    assert len(produits) == len(demo.CATALOGUE)
    a_changer = [p["sku"] for p in produits if p["reco"]["changement"]][:2]
    r = json.loads(appeler(url + "/api/appliquer", "POST", {"skus": a_changer}, jeton)[1])
    assert r["appliques"] == 2

    sim = json.loads(appeler(url + "/api/promo/simuler", "POST", {"sku": "CAF-BRE-250", "remise": 20, "duree": 7}, jeton)[1])
    assert sim["simulation"]["verdict"] in ("rentable", "neutre", "à éviter")

    fichier = json.loads(appeler(url + "/api/rapports", "POST", {}, jeton)[1])["fichier"]
    code, html, _ = appeler(f"{url}/rapports/{fichier}?jeton={jeton}")
    assert code == 200 and b"Rapport hebdomadaire" in html

    code, csv, entetes = appeler(f"{url}/api/export?format=shopify&jeton={jeton}")
    assert code == 200 and "attachment" in entetes["Content-Disposition"] and b"Variant Price" in csv

    assert appeler(url + "/api/retours", "POST", {"page": "prix", "note": 4, "commentaire": "clair"}, jeton)[0] == 200
    assert json.loads(appeler(url + "/api/retours", jeton=jeton)[1])[0]["note"] == 4

    assert appeler(url + "/api/donnees/supprimer", "POST", {"confirmation": "non"}, jeton)[0] == 400
    assert appeler(url + "/api/donnees/supprimer", "POST", {"confirmation": "SUPPRIMER"}, jeton)[0] == 200
    assert base.produits() == []


def test_securite(serveur):
    url, jeton, _ = serveur
    assert appeler(url + "/api/accueil")[0] == 403                               # sans jeton
    assert appeler(url + "/api/accueil", jeton="faux")[0] == 403                 # mauvais jeton
    assert appeler(url + "/api/accueil", jeton=jeton, entetes={"Host": "attaquant.com"})[0] == 403  # DNS rebinding
    assert appeler(url + "/rapports/..%2Fcurseur.sqlite?jeton=" + jeton)[0] == 404  # traversée de dossier
    assert appeler(url + "/../serveur.py")[0] == 404
    code, corps, _ = appeler(url + "/api/produits/INCONNU/prix", "POST", {"prix": 5}, jeton)
    assert code == 400 and "inconnu" in json.loads(corps)["erreur"]
    assert appeler(url + "/api/parametres", "POST", {"marge_min": 99}, jeton)[0] == 400
