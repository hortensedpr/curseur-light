"""Interface en anglais : page d'accueil, démo traduite, pages imprimables."""
from datetime import date

from curseur import demo
from curseur.base import Base
from curseur.serveur import Application, avec_langue


def test_langue_injectee_dans_la_page(tmp_path):
    from curseur.serveur import WEB
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "__LANGUE__" in html and 'src="/langue.js"' in html
    assert Application(Base(tmp_path / "b.sqlite"), tmp_path / "r", langue="en").langue == "en"
    assert Application(Base(tmp_path / "c.sqlite"), tmp_path / "r", langue="xx").langue == "fr"


def test_demo_en_anglais_memes_chiffres(tmp_path):
    fr, en = Base(tmp_path / "fr.sqlite"), Base(tmp_path / "en.sqlite")
    jour = date(2026, 12, 1).isoformat()
    demo.charger(fr, jour)
    demo.charger(en, jour, langue="en")
    pf = {p["sku"]: p for p in fr.produits(actifs_seulement=False)}
    pe = {p["sku"]: p for p in en.produits(actifs_seulement=False)}
    assert pe["THE-MAT-030"]["nom"] == "Ceremonial matcha 30 g" and pe["THE-MAT-030"]["categorie"] == "Tea"
    assert all(pf[k]["prix"] == pe[k]["prix"] and pf[k]["stock"] == pe[k]["stock"] for k in pf)
    concurrents = {r["concurrent"] for r in en.lignes("SELECT DISTINCT concurrent FROM prix_concurrents")}
    assert "Brûlerie du Nord" not in concurrents and "Northern Roasters" in concurrents


def test_pages_imprimables_recoivent_le_traducteur():
    assert avec_langue(b"<html><body>x</body></html>") == b'<html><body>x<script src="/langue.js"></script>\n</body></html>'
    assert avec_langue(b"pas de corps") == b"pas de corps"
