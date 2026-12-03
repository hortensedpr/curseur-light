"""Apprentissage automatique : un modèle de demande qui apprend à chaque vente.

Pour chaque produit et chaque canal, Curseur apprend :

    ln(ventes du jour + 0,5) = niveau
                              + élasticité × ln(prix / prix de référence)
                              + tendance × années écoulées
                              + effet samedi + effet dimanche
                              + bruit

C'est une **régression bayésienne en ligne** :

- **bayésienne** : on part d'un a priori raisonnable (l'élasticité de la
  catégorie, voir ``demande.py``) que les données corrigent peu à peu. Un
  produit récent n'a donc jamais de valeurs absurdes, et le modèle sait
  dire à quel point il est sûr de lui (écart-type de chaque coefficient) ;
- **en ligne** : le modèle ne garde que des *statistiques suffisantes*
  (XᵀX, Xᵀy, yᵀy, n). Chaque nouvelle journée de ventes s'y ajoute en
  quelques additions, sans relire tout l'historique. L'apprentissage est
  continu et léger, même sur des années de données ;
- **explicable** : chaque coefficient a un sens métier (sensibilité au prix,
  croissance, poids du week-end) et s'affiche tel quel.

Le modèle sert à trois choses :

1. fournir l'élasticité utilisée par la tarification, dès qu'il a vu assez
   de jours (``JOURS_MIN``) ;
2. **prévoir** les ventes à un prix donné, avec une précision **mesurée sur
   des jours que le modèle n'a jamais vus** (``evaluer``), et comparée à une
   méthode naïve ;
3. **explorer** (option) : l'échantillonnage de Thompson tire une
   élasticité plausible plutôt que la valeur moyenne. Les prix varient alors
   légèrement, toujours dans les garde-fous, et le modèle apprend plus vite
   là où il est le moins sûr.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from . import demande as demande_mod
from .base import Base

NB = 5                # coefficients : niveau, élasticité, tendance, samedi, dimanche
JOURS_MIN = 56        # jours observés avant que le modèle remplace l'estimation hebdomadaire
ECARTS_A_PRIORI = [2.0, None, 1.0, 0.5, 0.5]  # None : écart-type de l'élasticité a priori (catégorie)


# --------------------------------------------------------------------------
# Petite algèbre linéaire (5 × 5), sans dépendance
# --------------------------------------------------------------------------

def _inverse(m: list[list[float]]) -> list[list[float]]:
    """Inverse d'une matrice carrée par élimination de Gauss-Jordan avec pivot partiel."""
    n = len(m)
    a = [ligne[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, ligne in enumerate(m)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("matrice non inversible")
        a[col], a[pivot] = a[pivot], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(n):
            if r != col and a[r][col]:
                f = a[r][col]
                a[r] = [vr - f * vc for vr, vc in zip(a[r], a[col])]
    return [ligne[n:] for ligne in a]


def _produit(m: list[list[float]], v: list[float]) -> list[float]:
    return [sum(a * b for a, b in zip(ligne, v)) for ligne in m]


# --------------------------------------------------------------------------
# Statistiques suffisantes
# --------------------------------------------------------------------------

@dataclass
class Statistiques:
    xx: list[list[float]]
    xy: list[float]
    yy: float
    n: int
    jusqu_au: str      # dernier jour intégré
    p_ref: float       # prix de référence (fixé à la création du modèle)
    t_ref: int         # jour de référence (ordinal)

    @classmethod
    def vides(cls, p_ref: float, t_ref: int) -> "Statistiques":
        return cls([[0.0] * NB for _ in range(NB)], [0.0] * NB, 0.0, 0, "", p_ref, t_ref)

    def ajouter(self, x: list[float], y: float) -> None:
        for i in range(NB):
            self.xy[i] += x[i] * y
            for j in range(NB):
                self.xx[i][j] += x[i] * x[j]
        self.yy += y * y
        self.n += 1

    def caracteristiques(self, prix: float, jour: date) -> list[float]:
        return [1.0, math.log(prix / self.p_ref), (jour.toordinal() - self.t_ref) / 365.0,
                1.0 if jour.weekday() == 5 else 0.0, 1.0 if jour.weekday() == 6 else 0.0]

    def en_json(self) -> str:
        return json.dumps(self.__dict__)

    @classmethod
    def depuis_json(cls, texte: str) -> "Statistiques":
        return cls(**json.loads(texte))


# --------------------------------------------------------------------------
# Données d'apprentissage : une ligne par jour, hors promotions
# --------------------------------------------------------------------------

def _journees(base: Base, sku: str, canal: str, apres: str, jusqu_a: str) -> list[tuple[date, float, float]]:
    """(jour, prix en vigueur, unités vendues) pour chaque jour sans promo de ]apres, jusqu_a].

    Les jours sans vente comptent (0 unité) : ils disent aussi quelque chose
    de la demande. Le prix d'un jour sans vente est celui en vigueur ce
    jour-là, d'après l'historique des prix du canal.
    """
    ventes = {l["date"]: l for l in base.lignes(
        "SELECT date, SUM(quantite) AS q, SUM(quantite * prix_unitaire) / SUM(quantite) AS p, MAX(promo) AS promo "
        "FROM ventes WHERE sku = ? AND canal = ? AND date > ? AND date <= ? GROUP BY date",
        sku, canal, apres or "0000-00-00", jusqu_a)}
    premiere = base.ligne("SELECT MIN(date) AS d FROM ventes WHERE sku = ? AND canal = ?", sku, canal)["d"]
    if premiere is None:
        return []
    debut = max(date.fromisoformat(premiere), date.fromisoformat(apres) + timedelta(days=1) if apres else date.min)
    changements = base.lignes("SELECT date, ancien, nouveau FROM historique_prix WHERE sku = ? AND canal = ? ORDER BY date",
                              sku, canal)
    from . import canaux
    actuel = canaux.prix(base, sku, canal)

    def prix_en_vigueur(j: str) -> float:
        prix = changements[0]["ancien"] if changements and j < changements[0]["date"] else actuel
        for c in changements:
            if c["date"] <= j:
                prix = c["nouveau"]
        return prix

    resultat = []
    jour = debut
    fin = date.fromisoformat(jusqu_a)
    while jour <= fin:
        iso = jour.isoformat()
        ligne = ventes.get(iso)
        if ligne and ligne["promo"]:
            jour += timedelta(days=1)
            continue  # l'effet des promotions est mesuré à part (promotions.py)
        prix = ligne["p"] if ligne else prix_en_vigueur(iso)
        resultat.append((jour, prix, float(ligne["q"]) if ligne else 0.0))
        jour += timedelta(days=1)
    return resultat


def _statistiques(base: Base, sku: str, canal: str, jusqu_a: str, enregistrer: bool = True) -> Statistiques:
    """Statistiques à jour pour (sku, canal) : on ne traite que les jours nouveaux depuis la dernière fois."""
    ligne = base.ligne("SELECT stats FROM modeles WHERE sku = ? AND canal = ?", sku, canal) if enregistrer else None
    if ligne:
        stats = Statistiques.depuis_json(ligne["stats"])
        if stats.jusqu_au >= jusqu_a:
            return stats
    else:
        from . import canaux
        stats = Statistiques.vides(canaux.prix(base, sku, canal), date.fromisoformat(jusqu_a).toordinal())
    for jour, prix, q in _journees(base, sku, canal, stats.jusqu_au, jusqu_a):
        stats.ajouter(stats.caracteristiques(prix, jour), math.log(q + 0.5))
    stats.jusqu_au = jusqu_a
    if enregistrer:
        with base.transaction() as cx:
            cx.execute("INSERT OR REPLACE INTO modeles (sku, canal, stats) VALUES (?, ?, ?)", (sku, canal, stats.en_json()))
    return stats


# --------------------------------------------------------------------------
# Modèle a posteriori
# --------------------------------------------------------------------------

@dataclass
class Modele:
    sku: str
    canal: str
    coefficients: list[float]   # moyenne a posteriori
    covariance: list[list[float]]
    sigma2: float               # variance du bruit (en log)
    n_jours: int
    p_ref: float
    t_ref: int

    @property
    def elasticite(self) -> float:
        return self.coefficients[1]

    @property
    def ecart_type_elasticite(self) -> float:
        return math.sqrt(max(self.covariance[1][1], 0.0))

    @property
    def tendance_annuelle(self) -> float:
        """Croissance des ventes sur un an, à prix constant (0,15 = +15 %)."""
        return math.exp(self.coefficients[2]) - 1

    @property
    def mur(self) -> bool:
        """Assez de jours observés pour remplacer l'estimation hebdomadaire."""
        return self.n_jours >= JOURS_MIN

    def prevoir(self, prix: float, jour: date) -> float:
        """Ventes attendues ce jour-là à ce prix (espérance, correction log-normale incluse)."""
        stats = Statistiques.vides(self.p_ref, self.t_ref)
        x = stats.caracteristiques(prix, jour)
        moyenne_log = sum(c * v for c, v in zip(self.coefficients, x))
        return max(0.0, math.exp(moyenne_log + self.sigma2 / 2) - 0.5)

    def echantillon_elasticite(self, hasard: random.Random) -> float:
        """Élasticité tirée dans la loi a posteriori (échantillonnage de Thompson)."""
        tirage = hasard.gauss(self.elasticite, self.ecart_type_elasticite)
        return min(demande_mod.ELASTICITE_MAX, max(demande_mod.ELASTICITE_MIN, tirage))

    def en_dict(self) -> dict:
        return {"elasticite": round(self.elasticite, 2), "ecart_type_elasticite": round(self.ecart_type_elasticite, 2),
                "tendance_annuelle": round(self.tendance_annuelle * 100, 1),
                "effet_samedi": round((math.exp(self.coefficients[3]) - 1) * 100, 1),
                "effet_dimanche": round((math.exp(self.coefficients[4]) - 1) * 100, 1),
                "n_jours": self.n_jours, "mur": self.mur}


def _a_posteriori(stats: Statistiques, a_priori: list[float], ecarts: list[float]) -> tuple[list[float], list[list[float]], float]:
    precision0 = [[(1 / ecarts[i] ** 2 if i == j else 0.0) for j in range(NB)] for i in range(NB)]

    def resoudre(sigma2: float):
        precision = [[precision0[i][j] + stats.xx[i][j] / sigma2 for j in range(NB)] for i in range(NB)]
        covariance = _inverse(precision)
        droite = [precision0[i][i] * a_priori[i] + stats.xy[i] / sigma2 for i in range(NB)]
        return _produit(covariance, droite), covariance

    sigma2 = 0.3
    moyenne, covariance = resoudre(sigma2)
    if stats.n > NB + 5:  # bruit ré-estimé sur les résidus, puis seconde passe
        residus = stats.yy - 2 * sum(m * v for m, v in zip(moyenne, stats.xy)) \
            + sum(moyenne[i] * stats.xx[i][j] * moyenne[j] for i in range(NB) for j in range(NB))
        sigma2 = min(2.0, max(0.02, residus / (stats.n - NB)))
        moyenne, covariance = resoudre(sigma2)
    return moyenne, covariance, sigma2


def modele(base: Base, sku: str, canal: str, jour: str, stats: Optional[Statistiques] = None) -> Optional[Modele]:
    """Modèle à jour pour (sku, canal). ``None`` si ce produit ne s'est jamais vendu sur ce canal."""
    stats = stats or _statistiques(base, sku, canal, jour)
    if stats.n == 0:
        return None
    produit = base.produit(sku) or {}
    params = base.parametres()
    a_priori_e = demande_mod.elasticite(base, sku, produit.get("categorie", ""), params.elasticite_defaut)
    # Le niveau a priori : les ventes moyennes observées (en log), très peu contraint.
    niveau = stats.xy[0] / stats.n
    ecarts = [e if e is not None else 0.6 for e in ECARTS_A_PRIORI]
    moyenne, covariance, sigma2 = _a_posteriori(stats, [niveau, a_priori_e.valeur, 0.0, 0.0, 0.0], ecarts)
    return Modele(sku, canal, moyenne, covariance, sigma2, stats.n, stats.p_ref, stats.t_ref)


def hasard_reproductible(*cles: str) -> random.Random:
    """Générateur aléatoire fixé par des clés (produit, canal, jour) : même jour, même tirage."""
    graine = int(hashlib.sha256("|".join(cles).encode()).hexdigest()[:12], 16)
    return random.Random(graine)


# --------------------------------------------------------------------------
# Évaluation sur des jours jamais vus
# --------------------------------------------------------------------------

@dataclass
class Evaluation:
    """Erreur de prévision (WAPE = somme des écarts absolus / somme des ventes réelles).

    Mesurée par jour et par semaine. À la journée, le hasard des ventes
    (quelques unités par jour) domine toute méthode ; à la semaine, l'écart
    reflète surtout la qualité du modèle, et c'est l'échelle qui compte pour
    décider d'un prix.
    """

    erreur_modele: float        # par jour
    erreur_naive: float         # « chaque jour = moyenne des 28 derniers jours »
    jours: int
    unites: float
    erreur_modele_semaine: float = 0.0
    erreur_naive_semaine: float = 0.0

    @property
    def gain(self) -> float:
        """Réduction de l'erreur hebdomadaire par rapport à la méthode naïve (0,3 = 30 % d'erreur en moins)."""
        return 1 - self.erreur_modele_semaine / self.erreur_naive_semaine if self.erreur_naive_semaine else 0.0


def evaluer(base: Base, sku: str, canal: str, jour: str, horizon: int = 28, origines: int = 4) -> Optional[Evaluation]:
    """Validation glissante : le modèle est entraîné jusqu'à une date, puis prévoit les ``horizon`` jours suivants.

    On répète l'exercice depuis ``origines`` dates successives (il y a 28,
    56, 84… jours), pour couvrir des périodes avec et sans changement de prix.
    Le modèle ne voit jamais les jours sur lesquels il est évalué : c'est la
    mesure honnête de sa capacité à prévoir.
    """
    cumul = [0.0, 0.0, 0.0, 0.0]
    reel_total = 0.0
    nb_jours = 0
    for k in range(1, origines + 1):
        coupure = (date.fromisoformat(jour) - timedelta(days=horizon * k)).isoformat()
        fin = (date.fromisoformat(coupure) + timedelta(days=horizon)).isoformat()
        stats = _statistiques(base, sku, canal, coupure, enregistrer=False)
        if stats.n < JOURS_MIN:
            break
        m = modele(base, sku, canal, coupure, stats)
        naif = demande_mod.unites_par_jour(base, sku, (date.fromisoformat(coupure) - timedelta(days=27)).isoformat(),
                                           coupure, canal)
        jours = _journees(base, sku, canal, coupure, fin)
        reel = sum(q for _, _, q in jours)
        if not jours or reel == 0:
            continue
        semaines: dict[int, list[float]] = {}
        for j, p, q in jours:
            prevu = m.prevoir(p, j)
            cumul[0] += abs(prevu - q)
            cumul[1] += abs(naif - q)
            s = semaines.setdefault((j.toordinal() - jours[0][0].toordinal()) // 7, [0.0, 0.0, 0.0])
            s[0] += q
            s[1] += prevu
            s[2] += naif
        cumul[2] += sum(abs(prevu - vrai) for vrai, prevu, _ in semaines.values())
        cumul[3] += sum(abs(nv - vrai) for vrai, _, nv in semaines.values())
        reel_total += reel
        nb_jours += len(jours)
    if not reel_total:
        return None
    m, n, ms, ns = (round(c / reel_total, 3) for c in cumul)
    return Evaluation(m, n, nb_jours, reel_total, ms, ns)


def evaluer_tout(base: Base, jour: str, horizon: int = 28) -> Optional[Evaluation]:
    """Précision globale, pondérée par les volumes, sur tous les produits et tous les canaux."""
    from . import canaux
    totaux = [0.0, 0.0, 0.0, 0.0]
    unites = 0.0
    jours = 0
    for p in base.produits():
        for c in canaux.liste(base):
            e = evaluer(base, p["sku"], c["code"], jour, horizon)
            if e:
                for i, v in enumerate((e.erreur_modele, e.erreur_naive, e.erreur_modele_semaine, e.erreur_naive_semaine)):
                    totaux[i] += v * e.unites
                unites += e.unites
                jours += e.jours
    if not unites:
        return None
    m, n, ms, ns = (round(t / unites, 3) for t in totaux)
    return Evaluation(m, n, jours, unites, ms, ns)
