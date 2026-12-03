"""Alertes : prévenir l'utilisateur quand quelque chose bouge vraiment.

Cinq situations surveillées, chacune avec un message qui dit quoi faire :

| Alerte | Déclencheur (réglable) | Gravité |
|---|---|---|
| Un concurrent change fortement son prix | variation ≥ 10 % sur 7 jours | attention |
| Un concurrent est nettement moins cher | écart ≥ 15 % | attention |
| Marge sous le minimum | prix < coût × (1 + marge minimale) | urgent |
| Rupture de stock imminente | moins de 7 jours de ventes en stock | urgent |
| Pic ou chute de la demande | 7 derniers jours ≥ ×1,8 ou ≤ ×0,5 du rythme habituel (produits vendus au moins 1 fois par jour) | info |

Une même alerte n'est créée qu'une fois par jour et par produit.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import demande as demande_mod
from .base import Base
from .format import euros, nombre, pct


def detecter(base: Base, aujourd_hui: str) -> list[dict]:
    """Calcule les alertes du jour, les enregistre et renvoie les nouvelles."""
    params = base.parametres()
    nouvelles = []

    def ajouter(type_: str, sku: str, gravite: str, message: str) -> None:
        with base.transaction() as cx:
            curseur = cx.execute(
                "INSERT OR IGNORE INTO alertes (date, type, sku, gravite, message) VALUES (?, ?, ?, ?, ?)",
                (aujourd_hui, type_, sku, gravite, message),
            )
        if curseur.rowcount:
            nouvelles.append({"type": type_, "sku": sku, "gravite": gravite, "message": message})

    il_y_a_7j = (date.fromisoformat(aujourd_hui) - timedelta(days=7)).isoformat()
    for p in base.produits():
        sku, nom, prix = p["sku"], p["nom"], p["prix"]

        # 1 et 2 : mouvements des concurrents
        for c in base.lignes("SELECT DISTINCT concurrent FROM prix_concurrents WHERE sku = ?", sku):
            serie = base.lignes(
                "SELECT prix, date FROM prix_concurrents WHERE sku = ? AND concurrent = ? AND date <= ? ORDER BY date DESC LIMIT 2",
                sku, c["concurrent"], aujourd_hui,
            )
            if not serie or serie[0]["date"] < il_y_a_7j:
                continue
            dernier = serie[0]["prix"]
            if len(serie) == 2:
                variation = dernier / serie[1]["prix"] - 1
                if abs(variation) >= params.seuil_alerte_concurrent:
                    sens = "baisse" if variation < 0 else "hausse"
                    ajouter(f"concurrent_{sens}_{c['concurrent']}", sku, "attention",
                            f"{c['concurrent']} a passé « {nom} » de {euros(serie[1]['prix'])} à {euros(dernier)} "
                            f"({pct(variation, signe=True)}). Vérifiez votre positionnement.")
            if dernier < prix * (1 - params.seuil_ecart_concurrent):
                ajouter(f"concurrent_moins_cher_{c['concurrent']}", sku, "attention",
                        f"« {nom} » : {c['concurrent']} est à {euros(dernier)}, soit {pct(1 - dernier / prix)} "
                        f"de moins que votre prix ({euros(prix)}).")

        # 3 : marge
        if p["cout"] is not None and prix < p["cout"] * (1 + params.marge_min):
            ajouter("marge_basse", sku, "urgent",
                    f"« {nom} » est vendu {euros(prix)} pour un coût de {euros(p['cout'])} : "
                    f"marge sous le minimum de {pct(params.marge_min)}.")

        # 4 et 5 : stock et demande
        dem = demande_mod.analyser(base, sku, aujourd_hui, params.elasticite_defaut)
        if dem.couverture_jours is not None and dem.couverture_jours < params.jours_couverture_rupture:
            ajouter("rupture", sku, "urgent",
                    f"« {nom} » : plus que {p['stock']} en stock, soit environ {dem.couverture_jours:.0f} jours de ventes. "
                    "Réapprovisionnez ou évitez toute promo.")
        if dem.velocite is not None and dem.velocite >= 1.8:
            ajouter("demande_pic", sku, "info",
                    f"« {nom} » se vend {nombre(dem.velocite)} fois plus vite que d'habitude cette semaine.")
        elif dem.velocite is not None and dem.velocite <= 0.5:
            ajouter("demande_chute", sku, "info",
                    f"« {nom} » se vend {pct(1 - dem.velocite)} de moins que d'habitude cette semaine.")
    return nouvelles


def liste(base: Base, non_lues_seulement: bool = False, limite: int = 200) -> list[dict]:
    sql = "SELECT * FROM alertes" + (" WHERE lue = 0" if non_lues_seulement else "")
    sql += " ORDER BY date DESC, CASE gravite WHEN 'urgent' THEN 0 WHEN 'attention' THEN 1 ELSE 2 END, id DESC LIMIT ?"
    return base.lignes(sql, limite)


def marquer_lue(base: Base, identifiant: int) -> None:
    with base.transaction() as cx:
        cx.execute("UPDATE alertes SET lue = 1 WHERE id = ?", (identifiant,))
