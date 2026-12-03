"""Canaux de vente : la boutique en ligne et les magasins.

- Le **prix en ligne** (canal ``web``) est le prix de référence du produit
  (colonne ``produits.prix``).
- Chaque magasin peut avoir son propre prix (table ``prix_canaux``). Sans
  prix propre, il applique le prix en ligne : c'est le « prix national ».
- Chaque magasin a une **cadence d'étiquetage** : le nombre minimal de jours
  entre deux changements de prix. Sans étiquettes électroniques, changer un
  prix demande de réimprimer et de reposer l'étiquette en rayon, ce qui
  prend du temps et coûte de l'argent.

Ce module calcule aussi le **prix de référence légal** d'une promotion :
le prix le plus bas pratiqué sur le canal au cours des 30 jours précédents
(article L112-1-1 du Code de la consommation), à afficher à côté de toute
annonce de réduction.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from .base import Base

TYPES = ("en_ligne", "magasin")


def liste(base: Base, actifs_seulement: bool = True) -> list[dict]:
    sql = "SELECT * FROM canaux" + (" WHERE actif = 1" if actifs_seulement else "") + \
          " ORDER BY CASE type WHEN 'en_ligne' THEN 0 ELSE 1 END, nom"
    return base.lignes(sql)


def canal(base: Base, code: str) -> dict:
    c = base.ligne("SELECT * FROM canaux WHERE code = ?", code)
    if c is None:
        raise ValueError(f"Canal inconnu : {code}")
    return c


def ajouter(base: Base, code: str, nom: str, type_: str = "magasin", zone: str = "",
            frequence_etiquettes: int = 7) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", code):
        raise ValueError("Code de canal invalide : lettres minuscules, chiffres et tirets, 40 caractères au plus.")
    if type_ not in TYPES:
        raise ValueError("Type de canal inconnu : « en_ligne » ou « magasin ».")
    if not nom.strip():
        raise ValueError("Donnez un nom au canal.")
    if not 0 <= int(frequence_etiquettes) <= 90:
        raise ValueError("La cadence d'étiquetage va de 0 (étiquettes électroniques) à 90 jours.")
    with base.transaction() as cx:
        cx.execute(
            """INSERT INTO canaux (code, nom, type, zone, frequence_etiquettes) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET nom = excluded.nom, type = excluded.type, zone = excluded.zone,
                 frequence_etiquettes = excluded.frequence_etiquettes, actif = 1""",
            (code, nom.strip(), type_, zone.strip(), int(frequence_etiquettes)),
        )


def desactiver(base: Base, code: str) -> None:
    if code == "web":
        raise ValueError("La boutique en ligne ne peut pas être désactivée.")
    with base.transaction() as cx:
        cx.execute("UPDATE canaux SET actif = 0 WHERE code = ?", (code,))


def prix(base: Base, sku: str, code_canal: str = "web") -> float:
    """Prix en vigueur d'un produit sur un canal."""
    if code_canal != "web":
        ligne = base.ligne("SELECT prix FROM prix_canaux WHERE sku = ? AND canal = ?", sku, code_canal)
        if ligne:
            return ligne["prix"]
    produit = base.produit(sku)
    if produit is None:
        raise ValueError(f"Produit inconnu : {sku}")
    return produit["prix"]


def fixer_prix(base: Base, sku: str, code_canal: str, nouveau: float, jour: str,
               raison: str = "", auto: bool = False) -> None:
    """Change le prix d'un produit sur un canal, en gardant l'historique."""
    if code_canal == "web":
        base.changer_prix(sku, nouveau, jour, raison, auto)
        return
    canal(base, code_canal)
    if nouveau <= 0:
        raise ValueError("Le prix doit être positif.")
    ancien = prix(base, sku, code_canal)
    with base.transaction() as cx:
        cx.execute("""INSERT INTO prix_canaux (sku, canal, prix, date_maj) VALUES (?, ?, ?, ?)
                      ON CONFLICT(sku, canal) DO UPDATE SET prix = excluded.prix, date_maj = excluded.date_maj""",
                   (sku, code_canal, nouveau, jour))
        cx.execute("INSERT INTO historique_prix (sku, date, ancien, nouveau, raison, auto, canal) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (sku, jour, ancien, nouveau, raison, int(auto), code_canal))


def dernier_changement(base: Base, sku: str, code_canal: str) -> Optional[str]:
    ligne = base.ligne("SELECT MAX(date) AS d FROM historique_prix WHERE sku = ? AND canal = ?", sku, code_canal)
    return ligne["d"] if ligne else None


def changement_autorise(base: Base, sku: str, code_canal: str, jour: str) -> tuple[bool, Optional[str]]:
    """Le prix peut-il changer aujourd'hui sur ce canal, vu sa cadence d'étiquetage ?

    Renvoie (autorisé, date à partir de laquelle il le sera).
    """
    frequence = canal(base, code_canal)["frequence_etiquettes"]
    dernier = dernier_changement(base, sku, code_canal)
    if not frequence or not dernier:
        return True, None
    prochain = (date.fromisoformat(dernier) + timedelta(days=frequence)).isoformat()
    return jour >= prochain, prochain


def prix_reference_30j(base: Base, sku: str, code_canal: str, jour: str) -> float:
    """Prix le plus bas pratiqué sur le canal pendant les 30 jours avant ``jour``.

    C'est le prix de référence à afficher avec toute annonce de réduction
    (article L112-1-1 du Code de la consommation). On retient le plus bas :

    - des prix affichés pendant la période (historique des changements) ;
    - des prix payés lors de promotions passées sur ce canal pendant la période.
    """
    debut = (date.fromisoformat(jour) - timedelta(days=30)).isoformat()
    veille = (date.fromisoformat(jour) - timedelta(days=1)).isoformat()
    actuel = prix(base, sku, code_canal)
    changements = base.lignes(
        "SELECT date, ancien, nouveau FROM historique_prix WHERE sku = ? AND canal = ? AND date > ? ORDER BY date",
        sku, code_canal, debut)
    affiches = []
    if changements:
        affiches.append(changements[0]["ancien"])  # prix en vigueur au début de la période
        affiches += [c["nouveau"] for c in changements if c["date"] <= veille]
    else:
        affiches.append(actuel)
    promo = base.ligne("SELECT MIN(prix_unitaire) AS p FROM ventes WHERE sku = ? AND canal = ? AND promo = 1 "
                       "AND date BETWEEN ? AND ?", sku, code_canal, debut, veille)["p"]
    return round(min(affiches + ([promo] if promo else [])), 2)
