"""Import et export de fichiers : Shopify, WooCommerce ou CSV simple.

Le format est **détecté automatiquement** d'après les en-têtes du fichier :
l'utilisateur dépose son export tel quel, sans rien renommer.

Sécurité et RGPD : les exports de commandes contiennent des noms, e-mails,
adresses et téléphones de clients. Curseur n'en a pas besoin. Ces colonnes
ne sont **jamais lues** : seules les colonnes de la liste blanche
``_COLONNES_VENTES`` sont utilisées, et les ventes sont regroupées par
produit et par jour.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from .base import Base, contenance_depuis_nom


@dataclass
class Bilan:
    """Ce qu'un import a fait, à afficher à l'utilisateur."""

    format: str
    ajoutes: int = 0
    mis_a_jour: int = 0
    ignores: int = 0
    erreurs: list[str] = field(default_factory=list)

    def resume(self) -> str:
        texte = f"Format reconnu : {self.format}. {self.ajoutes} ajout(s), {self.mis_a_jour} mise(s) à jour"
        if self.ignores:
            texte += f", {self.ignores} ligne(s) ignorée(s)"
        return texte + "."


def _nombre(valeur: Optional[str]) -> Optional[float]:
    """Lit « 12,90 », « 12.90 », « 1 234,50 € » ou « $12.90 »."""
    if valeur is None:
        return None
    texte = str(valeur).strip().replace(" ", "").replace(" ", "").replace(" ", "")
    texte = texte.replace("€", "").replace("$", "").replace("EUR", "")
    if not texte:
        return None
    if "," in texte and "." in texte:      # 1.234,50 ou 1,234.50
        texte = texte.replace(".", "").replace(",", ".") if texte.rfind(",") > texte.rfind(".") else texte.replace(",", "")
    else:
        texte = texte.replace(",", ".")
    return float(texte)


def _lire(contenu: str) -> tuple[list[str], list[dict]]:
    contenu = contenu.lstrip("﻿")
    premiere = contenu.splitlines()[0] if contenu.strip() else ""
    separateur = ";" if premiere.count(";") > premiere.count(",") else ","
    lecteur = csv.DictReader(io.StringIO(contenu), delimiter=separateur)
    lignes = [{(k or "").strip(): (v or "").strip() for k, v in ligne.items()} for ligne in lecteur]
    return [c.strip() for c in (lecteur.fieldnames or [])], lignes


def _date(valeur: str) -> str:
    """« 2026-11-03 14:22:10 +0100 » ou « 03/11/2026 » → « 2026-11-03 »."""
    v = valeur.strip()
    if len(v) >= 10 and v[4] == "-":
        return v[:10]
    if len(v) >= 10 and v[2] == "/" and v[5] == "/":
        return f"{v[6:10]}-{v[3:5]}-{v[0:2]}"
    raise ValueError(f"date illisible « {valeur} »")


# --------------------------------------------------------------------------
# Catalogue produits
# --------------------------------------------------------------------------

_FORMATS_PRODUITS = {
    "Shopify": {"sku": "Variant SKU", "nom": "Title", "prix": "Variant Price", "cout": "Cost per item",
                "stock": "Variant Inventory Qty", "categorie": "Type", "handle": "Handle", "ean": "Variant Barcode"},
    "WooCommerce": {"sku": "SKU", "nom": "Name", "prix": "Regular price", "cout": "Cost",
                    "stock": "Stock", "categorie": "Categories", "handle": "", "ean": "GTIN, UPC, EAN, or ISBN"},
    "CSV simple": {"sku": "sku", "nom": "nom", "prix": "prix", "cout": "cout",
                   "stock": "stock", "categorie": "categorie", "handle": "", "ean": "ean"},
}


def importer_produits(base: Base, contenu: str) -> Bilan:
    """Importe ou met à jour le catalogue (prix, coût, stock)."""
    entetes, lignes = _lire(contenu)
    nom_format, colonnes = _detecter(entetes, _FORMATS_PRODUITS, ("sku", "prix"))
    bilan = Bilan(nom_format)
    titre_precedent = ""
    with base.transaction() as cx:
        for numero, ligne in enumerate(lignes, start=2):
            sku = ligne.get(colonnes["sku"], "")
            if not sku:
                bilan.ignores += 1
                continue
            try:
                prix = _nombre(ligne.get(colonnes["prix"]))
                if prix is None or prix <= 0:
                    raise ValueError("prix manquant ou nul")
                # Shopify ne répète pas le titre sur les lignes de variantes.
                nom = ligne.get(colonnes["nom"]) or titre_precedent or sku
                titre_precedent = nom
                stock = _nombre(ligne.get(colonnes["stock"])) if colonnes["stock"] else None
                existe = base.produit(sku) is not None
                contenance, unite = contenance_depuis_nom(nom)
                cx.execute(
                    """INSERT INTO produits (sku, nom, categorie, cout, prix, stock, handle, ean, contenance, unite_contenance)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(sku) DO UPDATE SET nom = excluded.nom, categorie = excluded.categorie,
                         cout = COALESCE(excluded.cout, produits.cout), prix = excluded.prix,
                         stock = COALESCE(excluded.stock, produits.stock),
                         handle = CASE WHEN excluded.handle != '' THEN excluded.handle ELSE produits.handle END,
                         ean = CASE WHEN excluded.ean != '' THEN excluded.ean ELSE produits.ean END,
                         contenance = COALESCE(produits.contenance, excluded.contenance),
                         unite_contenance = CASE WHEN produits.unite_contenance != '' THEN produits.unite_contenance
                                                 ELSE excluded.unite_contenance END""",
                    (sku, nom, ligne.get(colonnes["categorie"], "").split(">")[-1].split(",")[0].strip(),
                     _nombre(ligne.get(colonnes["cout"])) if colonnes["cout"] else None,
                     prix, int(stock) if stock is not None else None,
                     ligne.get(colonnes["handle"], "") if colonnes["handle"] else "",
                     ligne.get(colonnes.get("ean") or "", "").lstrip("'") if colonnes.get("ean") else "",
                     contenance, unite),
                )
                if existe:
                    bilan.mis_a_jour += 1
                else:
                    bilan.ajoutes += 1
            except ValueError as e:
                bilan.ignores += 1
                bilan.erreurs.append(f"Ligne {numero} : {e}")
    return bilan


# --------------------------------------------------------------------------
# Ventes
# --------------------------------------------------------------------------

_COLONNES_VENTES = {
    "Shopify (commandes)": {"date": "Created at", "sku": "Lineitem sku", "quantite": "Lineitem quantity",
                            "prix": "Lineitem price", "remise": "Lineitem discount"},
    "WooCommerce (commandes)": {"date": "Order Date", "sku": "SKU", "quantite": "Quantity",
                                "prix": "Item Cost", "remise": ""},
    "CSV simple": {"date": "date", "sku": "sku", "quantite": "quantite", "prix": "prix_unitaire",
                   "remise": "", "promo": "promo", "canal": "canal"},
    "Export de caisse": {"date": "date", "sku": "code_article", "quantite": "quantite", "prix": "prix_unitaire",
                         "remise": "remise", "canal": "magasin"},
}


def importer_ventes(base: Base, contenu: str, canal: str = "web") -> Bilan:
    """Importe un historique de ventes, regroupé par produit, canal, jour et prix payé.

    Seules les colonnes date / produit / quantité / prix / remise / canal sont
    lues : les données personnelles des clients ne sont jamais chargées.

    Pour un export de caisse, la colonne ``magasin`` donne le canal : un
    magasin inconnu est créé automatiquement. Le code article peut être la
    référence (SKU) ou le code-barres (EAN) du produit.
    """
    entetes, lignes = _lire(contenu)
    entetes = [_normaliser_entete(e) if _normaliser_entete(e) in _ALIAS_CAISSE.values() else e for e in entetes]
    lignes = [{(_normaliser_entete(k) if _normaliser_entete(k) in _ALIAS_CAISSE.values() else k): v
               for k, v in l.items()} for l in lignes]
    nom_format, colonnes = _detecter(entetes, _COLONNES_VENTES, ("date", "sku", "quantite", "prix"))
    bilan = Bilan(nom_format)
    par_ean = {r["ean"]: r["sku"] for r in base.lignes("SELECT sku, ean FROM produits WHERE ean != ''")}
    canaux_connus = {r["code"] for r in base.lignes("SELECT code FROM canaux")}
    cumul: dict[tuple, int] = defaultdict(int)
    for numero, ligne in enumerate(lignes, start=2):
        sku = ligne.get(colonnes["sku"], "")
        sku = par_ean.get(sku, sku)
        if not sku:
            bilan.ignores += 1  # frais de port, lignes vides…
            continue
        try:
            canal_ligne = _code_canal(ligne.get(colonnes.get("canal") or "", "")) or canal
            if canal_ligne not in canaux_connus:
                if nom_format != "Export de caisse":
                    raise ValueError(f"canal inconnu « {canal_ligne} » : créez-le d'abord dans Canaux")
                with base.transaction() as cx:
                    cx.execute("INSERT INTO canaux (code, nom, type, frequence_etiquettes) VALUES (?, ?, 'magasin', 7)",
                               (canal_ligne, ligne.get(colonnes["canal"], canal_ligne)))
                canaux_connus.add(canal_ligne)
                bilan.erreurs.append(f"Nouveau magasin créé : {canal_ligne}")
            quantite = int(_nombre(ligne.get(colonnes["quantite"])) or 0)
            prix = _nombre(ligne.get(colonnes["prix"]))
            if quantite <= 0 or prix is None:
                raise ValueError("quantité ou prix manquant")
            remise = _nombre(ligne.get(colonnes.get("remise") or "", "")) or 0.0
            promo = remise > 0 or ligne.get(colonnes.get("promo") or "", "") in ("1", "oui", "true", "yes")
            prix_paye = round(prix - remise / quantite, 2) if remise else prix
            cumul[(sku, _date(ligne[colonnes["date"]]), prix_paye, int(promo), canal_ligne)] += quantite
        except (ValueError, KeyError) as e:
            bilan.ignores += 1
            bilan.erreurs.append(f"Ligne {numero} : {e}")

    with base.transaction() as cx:
        for (sku, date, prix, promo, canal_v), quantite in cumul.items():
            curseur = cx.execute(
                """INSERT INTO ventes (sku, date, quantite, prix_unitaire, promo, canal) VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(sku, date, prix_unitaire, promo, canal) DO UPDATE SET quantite = excluded.quantite""",
                (sku, date, quantite, prix, promo, canal_v),
            )
            bilan.ajoutes += curseur.rowcount
    return bilan


# --------------------------------------------------------------------------
# Prix concurrents
# --------------------------------------------------------------------------

def importer_concurrents(base: Base, contenu: str, source: str = "import") -> Bilan:
    """CSV « concurrent, sku, prix, date » (relevés manuels ou export d'outil de veille)."""
    entetes, lignes = _lire(contenu)
    _detecter(entetes, {"Relevés concurrents": {c: c for c in ("concurrent", "sku", "prix", "date")}},
              ("concurrent", "sku", "prix", "date"))
    bilan = Bilan("Relevés concurrents")
    with base.transaction() as cx:
        for numero, ligne in enumerate(lignes, start=2):
            try:
                prix = _nombre(ligne["prix"])
                if not ligne["sku"] or not ligne["concurrent"] or not prix or prix <= 0:
                    raise ValueError("ligne incomplète")
                curseur = cx.execute(
                    """INSERT INTO prix_concurrents (sku, concurrent, prix, date, source) VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(sku, concurrent, date) DO UPDATE SET prix = excluded.prix""",
                    (ligne["sku"], ligne["concurrent"], prix, _date(ligne["date"]), source),
                )
                bilan.ajoutes += curseur.rowcount
            except (ValueError, KeyError) as e:
                bilan.ignores += 1
                bilan.erreurs.append(f"Ligne {numero} : {e}")
    return bilan


_ALIAS_CAISSE = {
    "magasin": "magasin", "boutique": "magasin", "point_de_vente": "magasin", "store": "magasin",
    "code_article": "code_article", "article": "code_article", "ean": "code_article", "code_barre": "code_article",
    "qte": "quantite", "qté": "quantite", "quantite": "quantite", "quantité": "quantite",
    "prix_unitaire": "prix_unitaire", "pu": "prix_unitaire", "prix_unitaire_ttc": "prix_unitaire",
    "remise": "remise", "date": "date", "date_ticket": "date",
}
"""En-têtes courants des exports de logiciels de caisse, ramenés à des noms communs."""


def _normaliser_entete(entete: str) -> str:
    cle = entete.strip().lower().replace(" ", "_").replace(".", "").replace("-", "_")
    return _ALIAS_CAISSE.get(cle, cle)


def _code_canal(nom: str) -> str:
    """« Magasin Lyon Part-Dieu » → « magasin-lyon-part-dieu »."""
    import re
    import unicodedata
    texte = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", texte).strip("-")[:40]


def _detecter(entetes: list[str], formats: dict, obligatoires: tuple) -> tuple[str, dict]:
    presents = set(entetes)
    for nom, colonnes in formats.items():
        if all(colonnes[c] in presents for c in obligatoires):
            return nom, {c: (v if v in presents else "") for c, v in colonnes.items()}
    attendu = " ou ".join(f"{n} ({', '.join(c[o] for o in obligatoires)})" for n, c in formats.items())
    raise ValueError(f"Format de fichier non reconnu. Colonnes attendues : {attendu}.")


# --------------------------------------------------------------------------
# Export des nouveaux prix vers la boutique
# --------------------------------------------------------------------------

def exporter_prix(base: Base, format: str = "csv") -> str:
    """Fichier de mise à jour des prix, à réimporter dans la boutique.

    - ``shopify`` : colonnes Handle / Variant SKU / Variant Price (import de produits Shopify) ;
    - ``woocommerce`` : SKU / Regular price ;
    - ``csv`` : sku / prix.
    """
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie)
    produits = base.produits()
    if format == "shopify":
        ecrivain.writerow(["Handle", "Title", "Variant SKU", "Variant Price"])
        for p in produits:
            ecrivain.writerow([p["handle"] or p["sku"].lower(), p["nom"], p["sku"], f"{p['prix']:.2f}"])
    elif format == "woocommerce":
        ecrivain.writerow(["SKU", "Regular price"])
        for p in produits:
            ecrivain.writerow([p["sku"], f"{p['prix']:.2f}"])
    elif format == "csv":
        ecrivain.writerow(["sku", "prix"])
        for p in produits:
            ecrivain.writerow([p["sku"], f"{p['prix']:.2f}"])
    else:
        raise ValueError("Format d'export inconnu : shopify, woocommerce ou csv.")
    return sortie.getvalue()
