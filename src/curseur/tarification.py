"""Prix dynamiques : quel prix proposer aujourd'hui, et pourquoi ?

Principe : on cherche le prix qui maximise l'objectif choisi (la marge par
défaut), à partir de la demande estimée, **dans des garde-fous que
l'utilisateur contrôle**. Chaque recommandation est accompagnée de ses
raisons, en français courant.

1. **Demande attendue à chaque prix** :
   ``ventes(p) = ventes actuelles × vélocité × (p / prix actuel) ^ élasticité``.
   La vélocité (demande des 7 derniers jours / rythme habituel) rend le prix
   dynamique : une demande qui s'emballe pousse vers le haut.
2. **Objectif** : marge = (p − coût) × ventes(p), ou chiffre d'affaires = p × ventes(p).
3. **Garde-fous**, dans cet ordre :
   - variation maximale par changement (10 % par défaut) ;
   - stock : en risque de rupture, on ne baisse pas ; en surstock, on ne monte pas ;
   - fourchette concurrentielle (si l'option est activée) ;
   - bornes manuelles du produit ;
   - **marge minimale sur le coût, jamais franchie**.
4. **Prix psychologiques** : le meilleur prix est cherché directement parmi
   les prix « ronds » autorisés (19,99 ou 19,90), qui respectent donc tous
   les garde-fous.
5. Si le gain attendu est nul ou si l'écart est inférieur au seuil (1 %),
   on ne change rien : changer de prix trop souvent brouille l'image de la
   boutique.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from . import apprentissage, canaux
from . import demande as demande_mod
from . import marche as marche_mod
from .base import Base, Parametres
from .format import euros, nombre, pct


@dataclass
class Recommandation:
    sku: str
    nom: str
    prix_actuel: float
    prix_recommande: float
    cout: Optional[float]
    raisons: list[str] = field(default_factory=list)
    confiance: str = "moyenne"        # faible | moyenne | bonne
    marge_actuelle: Optional[float] = None    # en % du prix
    marge_recommandee: Optional[float] = None
    gain_estime_jour: Optional[float] = None  # gain de marge estimé par jour, en €
    fourchette: Optional[tuple[float, float]] = None
    position_marche: str = "pas de données"
    elasticite: Optional[float] = None
    source_elasticite: str = ""
    velocite: Optional[float] = None
    couverture_jours: Optional[float] = None
    canal: str = "web"
    canal_nom: str = "Boutique en ligne"
    modele: Optional[dict] = None             # ce que le modèle appris sait du produit sur ce canal
    prochain_changement: Optional[str] = None  # date à partir de laquelle l'étiquette peut changer

    @property
    def variation(self) -> float:
        return (self.prix_recommande / self.prix_actuel - 1) * 100

    @property
    def changement(self) -> bool:
        return abs(self.prix_recommande - self.prix_actuel) >= 0.005

    def en_dict(self) -> dict:
        d = dict(self.__dict__)
        d["variation"] = round(self.variation, 1)
        d["changement"] = self.changement
        return d


def arrondir(prix: float, regle: str) -> float:
    """Arrondi psychologique au plus proche (19,99 ou 19,90).

    >>> arrondir(20.37, "99")
    19.99
    >>> arrondir(20.97, "99")
    20.99
    >>> arrondir(20.37, "90")
    20.4
    >>> arrondir(5.43, "99")
    5.49
    """
    if regle == "aucun":
        return round(prix, 2)
    if regle == "90":
        return round(round(prix * 10) / 10, 2)
    if prix < 10:  # petits prix : x,49 ou x,99
        candidats = [math.floor(prix) + 0.49, math.floor(prix) + 0.99, math.floor(prix) - 0.01]
    else:
        candidats = [math.floor(prix) + 0.99, math.floor(prix) - 0.01]
    return round(min((c for c in candidats if c > 0), key=lambda c: abs(c - prix)), 2)


def prix_psychologiques(bas: float, haut: float, regle: str) -> list[float]:
    """Tous les prix « ronds » autorisés entre deux bornes.

    >>> prix_psychologiques(8.2, 10.5, "99")
    [8.49, 8.99, 9.49, 9.99]
    >>> prix_psychologiques(19.0, 21.0, "90")[:3]
    [19.0, 19.1, 19.2]
    """
    if regle == "aucun":
        return []
    if regle == "90":
        return [k / 10 for k in range(math.ceil(bas * 10 - 1e-9), math.floor(haut * 10 + 1e-9) + 1)]
    points = []
    for n in range(max(0, math.floor(bas) - 1), math.ceil(haut) + 1):
        points += [n + 0.49, n + 0.99] if n < 10 else [n + 0.99]
    return [round(x, 2) for x in points if bas - 1e-9 <= x <= haut + 1e-9]


def recommander(base: Base, sku: str, aujourd_hui: str, params: Optional[Parametres] = None,
                canal: str = "web") -> Recommandation:
    params = params or base.parametres()
    produit = base.produit(sku)
    if produit is None:
        raise ValueError(f"Produit inconnu : {sku}")
    info_canal = canaux.canal(base, canal)
    magasin = info_canal["type"] == "magasin"
    p0, cout = canaux.prix(base, sku, canal), produit["cout"]
    marche = marche_mod.analyser(base, sku, aujourd_hui)
    dem = demande_mod.analyser(base, sku, aujourd_hui, params.elasticite_defaut, canal)
    e, source_e = dem.elasticite.valeur, dem.elasticite.source

    # Modèle appris sur ce canal : il prend le relais dès qu'il a vu assez de jours.
    appris = apprentissage.modele(base, sku, canal, aujourd_hui)
    explication_modele = None
    if appris and appris.mur:
        e = appris.elasticite
        source_e = "modèle appris"
        explication_modele = (f"Modèle appris sur {appris.n_jours} jours de ventes ({info_canal['nom']}) : "
                              f"sensibilité au prix {nombre(e, 2)} ± {nombre(appris.ecart_type_elasticite, 2)}.")
        if params.exploration:
            e = appris.echantillon_elasticite(apprentissage.hasard_reproductible(sku, canal, aujourd_hui))
            explication_modele += (f" Mode exploration : on teste l'hypothèse {nombre(e, 2)}, "
                                   "pour apprendre plus vite (toujours dans vos garde-fous).")

    reco = Recommandation(
        sku=sku, nom=produit["nom"], prix_actuel=p0, prix_recommande=p0, cout=cout,
        fourchette=marche.fourchette, position_marche=marche.position,
        elasticite=round(e, 2), source_elasticite=source_e,
        velocite=dem.velocite, couverture_jours=dem.couverture_jours,
        canal=canal, canal_nom=info_canal["nom"], modele=appris.en_dict() if appris else None,
    )
    raisons = reco.raisons
    if cout is not None:
        reco.marge_actuelle = round((p0 - cout) / p0 * 100, 1)

    # --- Bornes ---------------------------------------------------------
    bas, haut = p0 * (1 - params.variation_max), p0 * (1 + params.variation_max)
    plancher = cout * (1 + params.marge_min) if cout is not None else None
    changement_min = params.changement_min

    if magasin:
        # Cohérence omnicanale : le prix en magasin reste proche du prix en ligne.
        p_web = canaux.prix(base, sku, "web")
        c_bas, c_haut = p_web * (1 - params.ecart_max_canaux), p_web * (1 + params.ecart_max_canaux)
        if not c_bas - 0.005 <= p0 <= c_haut + 0.005:
            raisons.append(f"Écart avec le prix en ligne ({euros(p_web)}) supérieur à {pct(params.ecart_max_canaux)} : "
                           "on réaligne, pour qu'un client qui compare ne voie pas d'incohérence.")
        bas, haut = max(bas, c_bas), min(haut, c_haut)
        if haut < bas:  # écart trop grand pour être comblé en un seul pas : on va vers le prix en ligne
            bas = haut = min(max(p_web, p0 * (1 - params.variation_max)), p0 * (1 + params.variation_max))
        if info_canal["frequence_etiquettes"]:
            changement_min = max(changement_min, params.changement_min_magasin)

    if dem.couverture_jours is not None and dem.couverture_jours < params.jours_couverture_rupture:
        bas = max(bas, p0)
        raisons.append(f"Stock bas ({dem.couverture_jours:.0f} jours de ventes) : pas de baisse, pour éviter la rupture.")
    elif dem.couverture_jours is not None and dem.couverture_jours > params.jours_couverture_surstock:
        haut = min(haut, p0)
        raisons.append(f"Surstock ({dem.couverture_jours:.0f} jours de ventes) : pas de hausse, pour écouler le stock.")

    if params.rester_dans_fourchette and marche.fourchette:
        f_bas, f_haut = marche.fourchette
        if f_haut >= bas and f_bas <= haut:  # on ne restreint que si les deux zones se recouvrent
            bas, haut = max(bas, f_bas), min(haut, f_haut)
            if not f_bas <= p0 <= f_haut:
                raisons.append(f"Votre prix est hors de la fourchette du marché ({euros(f_bas)} – {euros(f_haut)}) : "
                               "on le rapproche, comme le prévoient vos réglages.")
    if produit["prix_min"]:
        bas = max(bas, produit["prix_min"])
    if produit["prix_max"]:
        haut = min(haut, produit["prix_max"])
    if plancher is not None:
        bas = max(bas, plancher)
        haut = max(haut, bas)

    # --- Optimisation ---------------------------------------------------
    rythme = max(dem.moyenne_jour_28j, 0.05)
    velocite = min(2.0, max(0.5, dem.velocite)) if dem.velocite else 1.0

    def objectif(p: float) -> float:
        ventes = rythme * velocite * (p / p0) ** e
        return ventes * ((p - cout) if params.objectif == "marge" and cout is not None else p)

    # On cherche directement parmi les prix « ronds » autorisés (19,99…) ;
    # s'il n'y en a aucun dans les bornes, on garde le meilleur prix au centime.
    candidats = prix_psychologiques(bas, haut, params.arrondi)
    if not candidats and params.arrondi == "99":
        candidats = prix_psychologiques(bas, haut, "90")  # bornes trop serrées : 11,50 plutôt que 11,47
    if not candidats:
        candidats = [round(bas + (haut - bas) * i / 200, 2) for i in range(201)] if haut > bas else [round(bas, 2)]
    prix = max(candidats, key=objectif)
    if abs(prix / p0 - 1) < changement_min or objectif(prix) <= objectif(p0) and bas <= p0 <= haut:
        prix = p0

    # Cadence d'étiquetage : en magasin sans étiquettes électroniques, on ne change pas trop souvent.
    if prix != p0 and magasin:
        autorise, prochain = canaux.changement_autorise(base, sku, canal, aujourd_hui)
        if not autorise:
            reco.prochain_changement = prochain
            raisons.append(f"Prix conseillé : {euros(prix)}, mais l'étiquette de ce magasin a changé récemment. "
                           f"Prochain changement possible le {prochain}.")
            prix = p0

    # --- Raisons, en clair -----------------------------------------------
    if plancher is not None and p0 < plancher:
        raisons.insert(0, f"Prix actuel sous la marge minimale de {pct(params.marge_min)} sur le coût : il faut remonter.")
    if marche.fourchette and marche.mediane:
        raisons.append(f"Marché : {marche.nb_concurrents} concurrent(s), médiane {euros(marche.mediane)}, "
                       f"votre prix est {marche.position} ({pct((marche.ecart_mediane) / 100, signe=True)}).")
    else:
        raisons.append("Aucun prix concurrent récent : recommandation basée sur vos seules ventes.")
    if dem.velocite is not None and dem.velocite >= 1.3:
        raisons.append(f"Demande forte cette semaine (×{nombre(dem.velocite)} par rapport à d'habitude).")
    elif dem.velocite is not None and dem.velocite <= 0.7:
        raisons.append(f"Demande faible cette semaine (×{nombre(dem.velocite)} par rapport à d'habitude).")
    if explication_modele:
        raisons.append(explication_modele)
    else:
        raisons.append(f"Sensibilité au prix ({dem.elasticite.source}) : {dem.elasticite.en_clair}.")
    if prix == p0:
        raisons.append("Le prix actuel est déjà proche de l'optimum : pas de changement conseillé.")

    reco.prix_recommande = prix
    if cout is not None:
        reco.marge_recommandee = round((prix - cout) / prix * 100, 1)
        marge = lambda p: rythme * velocite * (p / p0) ** e * (p - cout)  # noqa: E731
        reco.gain_estime_jour = round(marge(prix) - marge(p0), 2)
    reco.confiance = _confiance(dem, marche, appris)
    return reco


def _confiance(dem, marche, appris=None) -> str:
    points = 0
    if appris and appris.mur and appris.ecart_type_elasticite <= 0.5:
        points += 2
    else:
        points += {"produit": 2, "catégorie": 1}.get(dem.elasticite.source, 0)
    points += 1 if dem.moyenne_jour_28j >= 1 else 0
    points += 1 if marche.nb_concurrents >= 2 else 0
    return "bonne" if points >= 3 else "moyenne" if points >= 2 else "faible"


def recommander_tout(base: Base, aujourd_hui: str, canal: str = "web") -> list[Recommandation]:
    params = base.parametres()
    return [recommander(base, p["sku"], aujourd_hui, params, canal) for p in base.produits()]


def recommander_canaux(base: Base, sku: str, aujourd_hui: str) -> list[Recommandation]:
    """Recommandation pour chaque canal actif, site d'abord."""
    params = base.parametres()
    return [recommander(base, sku, aujourd_hui, params, c["code"]) for c in canaux.liste(base)]


def appliquer(base: Base, reco: Recommandation, aujourd_hui: str, auto: bool = False) -> bool:
    """Enregistre le nouveau prix (et son historique). Renvoie ``False`` s'il n'y avait rien à changer."""
    if not reco.changement:
        return False
    raison = reco.raisons[0] if reco.raisons else ""
    canaux.fixer_prix(base, reco.sku, reco.canal, reco.prix_recommande, aujourd_hui, raison, auto)
    return True
