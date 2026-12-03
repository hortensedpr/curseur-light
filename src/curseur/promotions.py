"""Promotions : est-ce qu'une remise rapporte vraiment ?

Une remise de 20 % sur un produit à 40 % de marge **divise la marge par
unité par deux**. Pour gagner de l'argent, la promo doit donc au moins
doubler les ventes. C'est le calcul que beaucoup de commerçants ne font pas.

Ce module :

- **mesure l'effet des promos passées** : ventes par jour pendant les
  promotions comparées aux jours normaux qui les entourent ;
- **simule une promo** avant de la lancer : ventes, chiffre d'affaires et
  marge attendus, et surtout la **hausse de ventes nécessaire pour ne rien
  perdre** ;
- renvoie un **verdict clair** : rentable, neutre ou à éviter ;
- donne le **prix de référence légal** à afficher (le plus bas des 30 jours
  précédents sur le canal, article L112-1-1 du Code de la consommation) et
  la remise qu'on peut réellement annoncer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from . import canaux
from . import demande as demande_mod
from .base import Base
from .format import euros, pct


@dataclass
class EffetPromo:
    hausse_ventes: float   # +80 = les ventes ont augmenté de 80 % pendant les promos
    jours_promo: int
    remise_moyenne: float  # en %


def mesurer_promos_passees(base: Base, sku: str, canal: Optional[str] = None) -> Optional[EffetPromo]:
    """Compare les ventes/jour en promo aux ventes/jour des 28 jours qui précèdent chaque promo."""
    jours_promo = base.lignes(
        "SELECT date, SUM(quantite) AS q, AVG(prix_unitaire) AS p FROM ventes WHERE sku = ? AND promo = 1 "
        "AND (? IS NULL OR canal = ?) GROUP BY date",
        sku, canal, canal,
    )
    if len(jours_promo) < 3:
        return None
    produit = base.produit(sku)
    hausses, remises = [], []
    for j in jours_promo:
        avant_debut = (date.fromisoformat(j["date"]) - timedelta(days=28)).isoformat()
        avant_fin = (date.fromisoformat(j["date"]) - timedelta(days=1)).isoformat()
        normal = base.ligne(
            """SELECT COALESCE(SUM(quantite), 0) AS total,
                      SUM(quantite * prix_unitaire) / NULLIF(SUM(quantite), 0) AS p,
                      (SELECT COUNT(DISTINCT date) FROM ventes WHERE sku = ? AND promo = 1
                         AND date BETWEEN ? AND ? AND (? IS NULL OR canal = ?)) AS jours_promo
               FROM ventes WHERE sku = ? AND promo = 0 AND date BETWEEN ? AND ? AND (? IS NULL OR canal = ?)""",
            sku, avant_debut, avant_fin, canal, canal, sku, avant_debut, avant_fin, canal, canal,
        )
        jours_normaux = 28 - normal["jours_promo"]
        normal["q"] = normal["total"] / jours_normaux if jours_normaux >= 14 else 0
        if normal["q"] > 0:
            hausses.append(j["q"] / normal["q"] - 1)
            prix_ref = normal["p"] or produit["prix"]
            remises.append(1 - j["p"] / prix_ref)
    if not hausses:
        return None
    return EffetPromo(round(100 * sum(hausses) / len(hausses), 1), len(jours_promo),
                      round(100 * sum(remises) / len(remises), 1))


@dataclass
class Simulation:
    remise: float                  # en %
    duree_jours: int
    prix_promo: float
    ventes_sans: float             # unités sur la période, sans promo
    ventes_avec: float
    ca_sans: float
    ca_avec: float
    marge_sans: Optional[float]
    marge_avec: Optional[float]
    hausse_necessaire: Optional[float]  # hausse de ventes (en %) pour garder la même marge
    hausse_prevue: float
    source: str                    # comment la hausse prévue a été estimée
    verdict: str
    explication: str
    canal: str = "web"
    prix_reference: Optional[float] = None   # prix le plus bas des 30 derniers jours (art. L112-1-1)
    remise_affichable: Optional[float] = None  # remise à annoncer, calculée sur ce prix de référence (en %)
    mention_legale: str = ""


def simuler(base: Base, sku: str, remise_pct: float, duree_jours: int, aujourd_hui: str,
            canal: str = "web") -> Simulation:
    if not 0 < remise_pct < 90:
        raise ValueError("La remise doit être comprise entre 0 et 90 %.")
    if not 1 <= duree_jours <= 90:
        raise ValueError("La durée doit être comprise entre 1 et 90 jours.")
    produit = base.produit(sku)
    if produit is None:
        raise ValueError(f"Produit inconnu : {sku}")
    params = base.parametres()
    prix, cout = canaux.prix(base, sku, canal), produit["cout"]
    d = remise_pct / 100
    prix_promo = round(prix * (1 - d), 2)

    dem = demande_mod.analyser(base, sku, aujourd_hui, params.elasticite_defaut, canal)
    rythme = max(dem.moyenne_jour_28j, 0.05)
    ventes_sans = rythme * duree_jours

    # Hausse prévue : l'historique de promos s'il existe, sinon l'élasticité.
    # Une promo affichée attire souvent plus qu'une simple baisse de prix : l'historique le capte.
    passe = mesurer_promos_passees(base, sku, canal) or mesurer_promos_passees(base, sku)
    hausse_elasticite = (1 - d) ** dem.elasticite.valeur - 1
    if passe and passe.remise_moyenne > 1:
        hausse = passe.hausse_ventes / 100 * (remise_pct / passe.remise_moyenne)
        source = f"vos {passe.jours_promo} jours de promo passés (+{pct((passe.hausse_ventes) / 100)} à −{pct((passe.remise_moyenne) / 100)})"
    else:
        hausse = hausse_elasticite
        source = f"la sensibilité au prix ({dem.elasticite.source})"
    ventes_avec = ventes_sans * (1 + hausse)

    marge_sans = marge_avec = necessaire = None
    if cout is not None:
        marge_sans = ventes_sans * (prix - cout)
        marge_avec = ventes_avec * (prix_promo - cout)
        if prix_promo > cout:
            necessaire = round(((prix - cout) / (prix_promo - cout) - 1) * 100, 1)

    stock = produit["stock"]
    if stock is not None and ventes_avec > stock:
        verdict = "à éviter"
        explication = (f"Stock insuffisant : la promo devrait écouler environ {ventes_avec:.0f} unités, "
                       f"il n'en reste que {stock}. Vous risquez la rupture en pleine promo.")
    elif cout is not None and prix_promo <= cout:
        verdict, explication = "à éviter", f"Le prix promo ({euros(prix_promo)}) est sous le coût ({euros(cout)}) : chaque vente fait perdre de l'argent."
    elif marge_avec is None:
        verdict, explication = "inconnu", "Renseignez le coût du produit pour savoir si la promo est rentable."
    elif marge_avec >= marge_sans * 1.02:
        verdict = "rentable"
        explication = (f"Il faut +{pct((necessaire) / 100)} de ventes pour compenser la remise ; "
                       f"on en attend +{pct((hausse * 100) / 100)}. Gain de marge estimé : {'+' if (marge_avec - marge_sans) >= 0 else ''}{euros(marge_avec - marge_sans)}.")
    elif marge_avec >= marge_sans * 0.98:
        verdict = "neutre"
        explication = (f"La hausse de ventes attendue (+{pct((hausse * 100) / 100)}) compense tout juste la remise. "
                       "Intéressant seulement pour gagner des clients ou écouler du stock.")
    else:
        verdict = "à éviter"
        explication = (f"Il faudrait +{pct((necessaire) / 100)} de ventes pour compenser la remise, "
                       f"on n'en attend que +{pct((hausse * 100) / 100)}. Perte de marge estimée : {'+' if (marge_avec - marge_sans) >= 0 else ''}{euros(marge_avec - marge_sans)}. "
                       "Essayez une remise plus faible.")

    # Prix de référence légal : la remise annoncée se calcule sur le prix le plus bas des 30 derniers jours.
    reference = canaux.prix_reference_30j(base, sku, canal, aujourd_hui)
    affichable = round((1 - prix_promo / reference) * 100, 1) if reference > prix_promo else 0.0
    mention = (f"À afficher : prix de référence {euros(reference)} (le plus bas des 30 derniers jours sur ce canal), "
               f"soit une remise annoncée de {pct(affichable / 100)}.")
    if reference < prix - 0.005:
        mention += (f" Attention : le prix a été plus bas récemment, la remise affichable ({pct(affichable / 100)}) "
                    f"est inférieure à la remise réelle sur le prix actuel ({pct(d)}).")
    if prix_promo >= reference:
        mention = (f"Le prix promo ({euros(prix_promo)}) n'est pas inférieur au prix le plus bas des 30 derniers jours "
                   f"({euros(reference)}) : ne l'annoncez pas comme une réduction.")

    return Simulation(
        canal=canal, prix_reference=reference, remise_affichable=affichable, mention_legale=mention,
        remise=remise_pct, duree_jours=duree_jours, prix_promo=prix_promo,
        ventes_sans=round(ventes_sans, 1), ventes_avec=round(ventes_avec, 1),
        ca_sans=round(ventes_sans * prix, 2), ca_avec=round(ventes_avec * prix_promo, 2),
        marge_sans=round(marge_sans, 2) if marge_sans is not None else None,
        marge_avec=round(marge_avec, 2) if marge_avec is not None else None,
        hausse_necessaire=necessaire, hausse_prevue=round(hausse * 100, 1),
        source=source, verdict=verdict, explication=explication,
    )


def meilleure_remise(base: Base, sku: str, duree_jours: int, aujourd_hui: str,
                     canal: str = "web") -> Optional[Simulation]:
    """La remise (de 5 à 40 %) qui maximise la marge, si l'une d'elles est rentable."""
    sims = [simuler(base, sku, r, duree_jours, aujourd_hui, canal) for r in range(5, 45, 5)]
    rentables = [s for s in sims if s.marge_avec is not None and s.verdict == "rentable"]
    return max(rentables, key=lambda s: s.marge_avec) if rentables else None
