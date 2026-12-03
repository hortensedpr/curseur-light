"""Étiquettes en magasin : ce qu'il faut changer en rayon, et le fichier pour étiquettes électroniques.

- **Magasin sans étiquettes électroniques** : une fiche imprimable liste les
  étiquettes à remplacer, rangées par rayon, avec l'ancien et le nouveau prix
  et une case à cocher une fois l'étiquette posée.
- **Magasin équipé** : un fichier CSV (code-barres, libellé, prix, prix à
  l'unité de mesure) à importer dans le logiciel des étiquettes électroniques.

Le **prix à l'unité de mesure** (au kilo, au litre) est calculé à partir de
la contenance du produit : il figure sur l'étiquette de la plupart des
produits préemballés.
"""

from __future__ import annotations

import csv
import io
from html import escape
from typing import Optional

from .. import canaux
from ..base import Base
from ..format import euros

_VERS_KG_L = {"g": (0.001, "kg"), "kg": (1, "kg"), "mg": (1e-6, "kg"), "ml": (0.001, "l"), "cl": (0.01, "l"), "l": (1, "l")}


def prix_unite_mesure(prix: float, contenance: Optional[float], unite: str) -> Optional[tuple[float, str]]:
    """Prix au kilo ou au litre.

    >>> prix_unite_mesure(7.90, 250, "g")
    (31.6, '€/kg')
    """
    if not contenance or unite not in _VERS_KG_L:
        return None
    facteur, ref = _VERS_KG_L[unite]
    return round(prix / (contenance * facteur), 2), f"€/{ref}"


def changements(base: Base, canal: str, depuis: str) -> list[dict]:
    """Produits dont le prix a changé sur ce canal depuis une date (dernier changement par produit)."""
    lignes = base.lignes(
        """SELECT h.sku, p.nom, p.categorie, p.ean, p.contenance, p.unite_contenance,
                  (SELECT ancien FROM historique_prix h2 WHERE h2.sku = h.sku AND h2.canal = h.canal AND h2.date >= ?
                   ORDER BY h2.date, h2.id LIMIT 1) AS ancien,
                  MAX(h.date) AS date
           FROM historique_prix h JOIN produits p ON p.sku = h.sku
           WHERE h.canal = ? AND h.date >= ? GROUP BY h.sku ORDER BY p.categorie, p.nom""",
        depuis, canal, depuis)
    resultat = []
    for l in lignes:
        nouveau = canaux.prix(base, l["sku"], canal)
        if abs(nouveau - l["ancien"]) < 0.005:
            continue  # revenu au prix de départ : rien à changer en rayon
        resultat.append({**l, "nouveau": nouveau,
                         "unite_mesure": prix_unite_mesure(nouveau, l["contenance"], l["unite_contenance"])})
    return resultat


def fichier_etiquettes_electroniques(base: Base, canal: str) -> str:
    """CSV de tous les prix du magasin, au format courant des logiciels d'étiquettes électroniques."""
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=";")
    ecrivain.writerow(["ean", "sku", "libelle", "prix", "prix_unite_mesure", "unite_mesure"])
    for p in base.produits():
        prix = canaux.prix(base, p["sku"], canal)
        um = prix_unite_mesure(prix, p["contenance"], p["unite_contenance"])
        ecrivain.writerow([p["ean"], p["sku"], p["nom"], f"{prix:.2f}".replace(".", ","),
                           f"{um[0]:.2f}".replace(".", ",") if um else "", um[1] if um else ""])
    return sortie.getvalue()


def fiche_html(base: Base, canal: str, depuis: str, jour: str) -> str:
    """Fiche imprimable des étiquettes à changer en rayon."""
    info = canaux.canal(base, canal)
    liste = changements(base, canal, depuis)
    lignes, categorie = [], None
    for c in liste:
        if c["categorie"] != categorie:
            categorie = c["categorie"]
            lignes.append(f'<tr class="rayon"><th colspan="5">{escape(categorie or "Sans rayon")}</th></tr>')
        um = f"{euros(c['unite_mesure'][0])}/{c['unite_mesure'][1][2:]}" if c["unite_mesure"] else "—"
        sens = "hausse" if c["nouveau"] > c["ancien"] else "baisse"
        lignes.append(
            f"<tr><td>{escape(c['nom'])}<br><small>{escape(c['ean'] or c['sku'])}</small></td>"
            f"<td>{escape(euros(c['ancien']))}</td><td class=\"{sens}\"><b>{escape(euros(c['nouveau']))}</b></td>"
            f"<td>{escape(um)}</td><td class=\"case\">☐</td></tr>")
    corps = "".join(lignes) or '<tr><td colspan="5">Aucune étiquette à changer sur cette période.</td></tr>'
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Étiquettes à changer · {escape(info['nom'])}</title>
<style>
 body {{ font: 14px/1.4 system-ui, sans-serif; margin: 1.5cm; color: #111; }}
 h1 {{ font-size: 1.3rem; margin: 0; }} .sous {{ color: #555; margin: .2rem 0 1rem; }}
 table {{ width: 100%; border-collapse: collapse; }} th, td {{ border-bottom: 1px solid #ccc; padding: .45rem; text-align: left; }}
 tr.rayon th {{ background: #f0f0f0; font-size: .95rem; }} small {{ color: #666; }}
 td.hausse b {{ color: #b3261e; }} td.baisse b {{ color: #1a7f5a; }} td.case {{ font-size: 1.4rem; text-align: center; }}
 @media print {{ body {{ margin: 1cm; }} }}
</style></head><body>
<h1>Étiquettes à changer · {escape(info['nom'])}</h1>
<p class="sous">Changements de prix du {escape(depuis)} au {escape(jour)} · {len(liste)} étiquette(s) · cochez chaque étiquette posée.</p>
<table><tr><th>Produit</th><th>Ancien prix</th><th>Nouveau prix</th><th>Prix à l'unité de mesure</th><th>Posée</th></tr>{corps}</table>
</body></html>"""
