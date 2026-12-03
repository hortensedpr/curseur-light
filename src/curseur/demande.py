"""Comprendre la demande : tendances, saisonnalité, sensibilité au prix, temps réel.

Trois questions par produit :

1. **Les ventes montent-elles ou baissent-elles ?** On compare les 28
   derniers jours aux 28 précédents.
2. **Les clients réagissent-ils au prix ?** C'est l'*élasticité-prix* :
   -1,5 signifie qu'une hausse de 10 % fait baisser les ventes d'environ
   15 %. On l'estime à partir de l'historique (régression log-log sur les
   semaines, tendance neutralisée), puis on la combine avec celle de la
   catégorie et une valeur par défaut, chacune pesant selon sa précision.
   La source dominante est toujours affichée : l'utilisateur sait sur quoi
   repose la recommandation.
3. **Que se passe-t-il en ce moment ?** La *vélocité* compare les ventes
   des 7 derniers jours au rythme habituel. Un ratio de 1,8 signifie une
   demande 80 % au-dessus de la normale.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from .base import Base

ELASTICITE_MIN, ELASTICITE_MAX = -4.0, -0.3
"""Bornes de prudence : au-delà, l'estimation vient plus du bruit que des clients."""


@dataclass
class Elasticite:
    valeur: float
    source: str        # ce qui pèse le plus : « produit », « catégorie » ou « défaut »
    fiabilite: float   # part des données du produit dans le résultat (0 à 1)

    @property
    def en_clair(self) -> str:
        effet = abs(self.valeur) * 10
        return f"une hausse de 10 % du prix fait baisser les ventes d'environ {effet:.0f} %"


@dataclass
class Demande:
    sku: str
    moyenne_jour_28j: float        # ventes moyennes par jour, 28 derniers jours
    moyenne_jour_28j_avant: float  # même chose, 28 jours plus tôt
    moyenne_jour_7j: float
    velocite: Optional[float]      # 7 derniers jours / rythme habituel
    tendance: Optional[float]      # évolution en % entre les deux périodes de 28 jours
    couverture_jours: Optional[float]  # jours de stock au rythme actuel
    saisonnalite: dict[int, float]     # jour de semaine (0 = lundi) -> coefficient
    elasticite: Elasticite


def _jour(d: str, decalage: int) -> str:
    return (date.fromisoformat(d) + timedelta(days=decalage)).isoformat()


def unites_par_jour(base: Base, sku: str, debut: str, fin: str, canal: Optional[str] = None) -> float:
    """Ventes moyennes par jour sur [debut, fin], jours sans vente compris (tous canaux si ``canal`` est vide)."""
    total = base.ligne("SELECT COALESCE(SUM(quantite), 0) AS q FROM ventes WHERE sku = ? AND date BETWEEN ? AND ? "
                       "AND (? IS NULL OR canal = ?)", sku, debut, fin, canal, canal)["q"]
    jours = (date.fromisoformat(fin) - date.fromisoformat(debut)).days + 1
    return total / jours


def analyser(base: Base, sku: str, aujourd_hui: str, elasticite_defaut: float = -1.5,
             canal: Optional[str] = None) -> Demande:
    """Demande d'un produit, sur un canal ou sur tous (``canal=None``).

    Le stock est commun à tous les canaux : la couverture se calcule donc
    toujours avec le rythme de ventes total.
    """
    produit = base.produit(sku) or {}
    m28 = unites_par_jour(base, sku, _jour(aujourd_hui, -27), aujourd_hui, canal)
    m28_avant = unites_par_jour(base, sku, _jour(aujourd_hui, -55), _jour(aujourd_hui, -28), canal)
    m7 = unites_par_jour(base, sku, _jour(aujourd_hui, -6), aujourd_hui, canal)
    habituel = unites_par_jour(base, sku, _jour(aujourd_hui, -34), _jour(aujourd_hui, -7), canal)

    # Sous ~1 vente par jour, une semaine ne dit rien : le hasard domine.
    velocite = round(m7 / habituel, 2) if habituel >= 1.0 else None
    tendance = round((m28 / m28_avant - 1) * 100, 1) if m28_avant >= 0.2 else None
    stock = produit.get("stock")
    if canal is not None:  # stock partagé : rythme tous canaux confondus
        m7_total = unites_par_jour(base, sku, _jour(aujourd_hui, -6), aujourd_hui)
        m28_total = unites_par_jour(base, sku, _jour(aujourd_hui, -27), aujourd_hui)
        rythme = max(m7_total, m28_total)
    else:
        rythme = max(m7, m28)
    couverture = round(stock / rythme, 1) if stock is not None and rythme > 0 else None

    return Demande(
        sku=sku, moyenne_jour_28j=round(m28, 2), moyenne_jour_28j_avant=round(m28_avant, 2),
        moyenne_jour_7j=round(m7, 2), velocite=velocite, tendance=tendance, couverture_jours=couverture,
        saisonnalite=saisonnalite_hebdo(base, sku, aujourd_hui, canal=canal),
        elasticite=elasticite(base, sku, produit.get("categorie", ""), elasticite_defaut, canal),
    )


def saisonnalite_hebdo(base: Base, sku: str, aujourd_hui: str, semaines: int = 12,
                       canal: Optional[str] = None) -> dict[int, float]:
    """Poids de chaque jour de la semaine (1,0 = un jour moyen)."""
    lignes = base.lignes("SELECT date, SUM(quantite) AS q FROM ventes WHERE sku = ? AND date BETWEEN ? AND ? "
                         "AND (? IS NULL OR canal = ?) GROUP BY date",
                         sku, _jour(aujourd_hui, -7 * semaines + 1), aujourd_hui, canal, canal)
    par_jour = defaultdict(float)
    for l in lignes:
        par_jour[date.fromisoformat(l["date"]).weekday()] += l["q"]
    total = sum(par_jour.values())
    if not total:
        return {j: 1.0 for j in range(7)}
    return {j: round(7 * par_jour[j] / total, 2) for j in range(7)}


def _ventes_hebdo_prix(base: Base, skus: list[str], canal: Optional[str] = None) -> list[tuple[str, float, float, float]]:
    """(série, prix moyen pondéré, unités, n° de semaine) par produit, canal et semaine, hors promotions.

    Une « série » est un couple produit|canal : on ne mélange jamais deux
    canaux dans un même point, leurs prix et leurs volumes diffèrent.
    Seules les semaines à un seul prix sont gardées : une semaine coupée par
    un changement de prix ou une promo mélangerait deux régimes.
    """
    marques = ",".join("?" * len(skus))
    lignes = base.lignes(
        f"""SELECT sku || '|' || canal AS serie, strftime('%Y-%W', date) AS semaine,
                   SUM(CASE WHEN promo = 0 THEN quantite END) AS q,
                   SUM(CASE WHEN promo = 0 THEN quantite * prix_unitaire END)
                     / SUM(CASE WHEN promo = 0 THEN quantite END) AS p,
                   MIN(julianday(date)) / 7.0 AS t,
                   MAX(CASE WHEN promo = 0 THEN prix_unitaire END)
                     - MIN(CASE WHEN promo = 0 THEN prix_unitaire END) AS dispersion,
                   SUM(promo) AS jours_promo
            FROM ventes WHERE sku IN ({marques}) AND (? IS NULL OR canal = ?) GROUP BY sku, canal, semaine
            HAVING q > 0 AND dispersion < 0.01 AND jours_promo = 0""",
        *skus, canal, canal,
    )
    return [(l["serie"], l["p"], l["q"], l["t"]) for l in lignes]


def _centrer(lignes: list[tuple[str, float, float, float]]) -> list[tuple[float, float, float]]:
    """Ramène chaque série sur sa propre moyenne (prix et volumes relatifs).

    Ainsi, un produit à 30 € et un autre à 7 €, ou un magasin qui vend deux
    fois moins que le site, peuvent être analysés ensemble : seule compte la
    réaction des ventes aux variations de prix.
    """
    par_serie = defaultdict(list)
    for s, p, q, t in lignes:
        par_serie[s].append((p, q, t))
    points = []
    for serie in par_serie.values():
        if len(serie) < 3:
            continue
        gp = math.exp(sum(math.log(p) for p, _, _ in serie) / len(serie))
        gq = math.exp(sum(math.log(q) for _, q, _ in serie) / len(serie))
        points += [(p / gp, q / gq, t) for p, q, t in serie]
    return points


def _regression(points: list[tuple[float, float, float]]) -> Optional[tuple[float, float, float]]:
    """Élasticité et R² de ln(q) = a + b·ln(p) + c·t.

    Le terme de temps ``t`` neutralise la tendance de fond des ventes : sans
    lui, une boutique en croissance qui monte ses prix ferait croire à des
    clients insensibles au prix. Renvoie ``None`` si le prix a trop peu varié.
    """
    if len(points) < 8:
        return None
    xs = [math.log(p) for p, _, _ in points]
    ys = [math.log(q) for _, q, _ in points]
    ts = [t for _, _, t in points]
    n = len(xs)
    mx, my, mt = sum(xs) / n, sum(ys) / n, sum(ts) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx / n < 0.0004:  # écart-type du ln(prix) < 2 % : pas assez de variation
        return None
    stt = sum((t - mt) ** 2 for t in ts)
    sxt = sum((x - mx) * (t - mt) for x, t in zip(xs, ts))
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    sty = sum((t - mt) * (y - my) for t, y in zip(ts, ys))
    det = sxx * stt - sxt * sxt
    if det <= 1e-12:
        return None
    b = (sxy * stt - sty * sxt) / det
    c = (sty * sxx - sxy * sxt) / det
    syy = sum((y - my) ** 2 for y in ys)
    residus = sum((y - my - b * (x - mx) - c * (t - mt)) ** 2 for x, y, t in zip(xs, ys, ts))
    variance = residus / max(1, n - 3)
    erreur_type = math.sqrt(variance * stt / det)  # incertitude sur b
    return b, ((1 - residus / syy) if syy else 0.0), erreur_type


def _combiner(estimation: float, erreur: float, a_priori: float, ecart_a_priori: float) -> tuple[float, float, float]:
    """Moyenne d'une estimation et d'un a priori, chacun pondéré par sa précision.

    Renvoie (valeur combinée, écart-type combiné, poids des données).
    C'est le « rétrécissement » : une estimation bruitée est ramenée vers
    l'a priori, une estimation précise l'emporte.

    >>> v, _, w = _combiner(-4.0, 2.0, -1.5, 0.8)  # données très bruitées
    >>> round(v, 2), round(w, 2)
    (-1.84, 0.14)
    """
    precision_donnees, precision_a_priori = 1 / erreur ** 2, 1 / ecart_a_priori ** 2
    poids = precision_donnees / (precision_donnees + precision_a_priori)
    valeur = poids * estimation + (1 - poids) * a_priori
    return valeur, math.sqrt(1 / (precision_donnees + precision_a_priori)), poids


ECART_A_PRIORI = 0.8
"""Incertitude sur l'élasticité par défaut : la plupart des produits courants sont entre -0,5 et -3."""
ECART_ENTRE_PRODUITS = 0.5
"""Dispersion des élasticités entre produits d'une même catégorie."""


def elasticite(base: Base, sku: str, categorie: str, defaut: float = -1.5,
               canal: Optional[str] = None) -> Elasticite:
    """Élasticité estimée en trois étages : défaut → catégorie → produit.

    1. On part d'une valeur par défaut prudente (-1,5 ± 0,8).
    2. Si la catégorie a assez d'historique, on combine son estimation avec ce défaut.
    3. On combine ensuite l'estimation propre au produit avec le résultat de la catégorie.

    À chaque étage, les données pèsent selon leur précision : un produit qui
    a connu peu de changements de prix est ramené vers sa catégorie au lieu
    de produire une valeur extrême. ``fiabilite`` = part des données du
    produit dans le résultat final.
    """
    valeur, ecart, source = defaut, ECART_A_PRIORI, "défaut"

    if categorie:
        valeur, ecart, source = _a_priori_categorie(base, categorie, defaut)

    poids_produit = 0.0
    estimation = _regression(_centrer(_ventes_hebdo_prix(base, [sku], canal)))
    if estimation and estimation[2] > 0:
        a_priori_ecart = math.sqrt(ecart ** 2 + ECART_ENTRE_PRODUITS ** 2)
        valeur, ecart, poids_produit = _combiner(estimation[0], estimation[2], valeur, a_priori_ecart)
        if poids_produit >= 0.5:
            source = "produit"
    return Elasticite(_borner(valeur), source, round(poids_produit, 2))


def _a_priori_categorie(base: Base, categorie: str, defaut: float) -> tuple[float, float, str]:
    """Élasticité de la catégorie, combinée avec la valeur par défaut.

    Le résultat est mis en cache tant que les ventes ne changent pas : il
    sert à tous les produits de la catégorie, inutile de le recalculer.
    """
    version = base.ligne("SELECT COUNT(*) AS n, MAX(id) AS m FROM ventes")
    cle = (categorie, defaut, version["n"], version["m"])
    cache = base.__dict__.setdefault("_cache_categories", {})
    if cle in cache:
        return cache[cle]

    valeur, ecart, source = defaut, ECART_A_PRIORI, "défaut"
    skus = [r["sku"] for r in base.lignes("SELECT sku FROM produits WHERE categorie = ?", categorie)]
    estimation = _regression(_centrer(_ventes_hebdo_prix(base, skus)))
    if estimation and estimation[2] > 0:
        valeur, ecart, poids = _combiner(estimation[0], estimation[2], valeur, ecart)
        if poids >= 0.5:
            source = "catégorie"
    for ancienne in [k for k in cache if k[2:] != cle[2:]]:  # on oublie les versions périmées
        del cache[ancienne]
    cache[cle] = (valeur, ecart, source)
    return cache[cle]


def _borner(e: float) -> float:
    return round(min(ELASTICITE_MAX, max(ELASTICITE_MIN, e)), 2)
