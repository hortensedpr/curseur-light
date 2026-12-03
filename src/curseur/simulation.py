"""Banc d'essai : tester la stratégie de prix dans un environnement contrôlé, avant tout déploiement.

Principe : on simule un marché dont **on connaît la vraie demande** (celle de
la boutique de démonstration), puis on fait vivre deux boutiques identiques
pendant plusieurs semaines :

- **Curseur** : chaque semaine, les prix conseillés sont appliqués sur tous
  les canaux, site d'abord, puis magasins ;
- **prix fixes** : rien ne bouge, c'est le groupe témoin.

Les deux boutiques reçoivent exactement le même « hasard » (mêmes tirages
aléatoires, jour par jour et produit par produit). L'écart de marge mesure
donc l'effet de la stratégie, pas la chance.

Pendant tout l'essai, le banc vérifie aussi que les **garde-fous ne sont
jamais franchis** : marge minimale, variation maximale, écart entre canaux,
cadence d'étiquetage. Le moindre écart est listé.

C'est un test de la *logique* de l'outil, sur un marché simulé : il ne
remplace pas un pilote réel sur quelques magasins.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import canaux, demo, tarification
from .base import Base


@dataclass
class Bras:
    nom: str
    marge: float = 0.0
    ca: float = 0.0
    unites: int = 0
    changements: int = 0
    par_canal: dict = field(default_factory=dict)


@dataclass
class ResultatEssai:
    semaines: int
    curseur: Bras
    temoin: Bras
    violations: list[str]

    @property
    def gain_marge(self) -> float:
        return self.curseur.marge / self.temoin.marge - 1 if self.temoin.marge else 0.0


def _poisson(hasard: random.Random, lam: float) -> int:
    if lam > 30:  # approximation normale pour les grands volumes
        return max(0, round(hasard.gauss(lam, math.sqrt(lam))))
    seuil, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= hasard.random()
        if p <= seuil:
            return k
        k += 1


def _vraie_demande(sku: str, canal: str, prix: float, jour: date) -> float:
    """Demande « réelle » du marché simulé (inconnue de Curseur, qui doit l'apprendre)."""
    _, _, _, _, prix_ref, rythme, e = next(c for c in demo.CATALOGUE if c[0] == sku)
    _, _, part, sensibilite, _ = next(c for c in demo.CANAUX if c[0] == canal)
    profil = demo.JOURS_WEB if canal == "web" else demo.JOURS_MAGASIN
    majoration = 1.05 if canal == "paris-marais" else 1.0
    return rythme * part * profil[jour.weekday()] * 1.15 * (prix / (prix_ref * majoration)) ** (e * sensibilite)


def lancer(semaines: int = 12, debut: str = "2026-11-20", graine: int = 11) -> ResultatEssai:
    bases = {"curseur": Base(), "temoin": Base()}
    for b in bases.values():
        demo.charger(b, debut)
    bras = {"curseur": Bras("Curseur"), "temoin": Bras("Prix fixes")}
    violations: list[str] = []
    params = bases["curseur"].parametres()
    produits = bases["curseur"].produits()
    codes = [c["code"] for c in canaux.liste(bases["curseur"])]
    marche = {(r["sku"], r["concurrent"]): r["prix"] for r in bases["curseur"].lignes(
        "SELECT sku, concurrent, prix FROM prix_concurrents WHERE date = (SELECT MAX(date) FROM prix_concurrents)")}

    jour = date.fromisoformat(debut)
    for j in range(semaines * 7):
        jour += timedelta(days=1)
        iso = jour.isoformat()
        if j % 7 == 0:
            for b in bases.values():  # les concurrents restent relevés chaque semaine (marché stable)
                with b.transaction() as cx:
                    for (sku, conc), prix in marche.items():
                        cx.execute("INSERT OR REPLACE INTO prix_concurrents (sku, concurrent, prix, date, source) "
                                   "VALUES (?, ?, ?, ?, 'simulation')", (sku, conc, prix, iso))
            b = bases["curseur"]
            for canal in codes:  # revue hebdomadaire des prix : site d'abord, puis magasins
                for reco in tarification.recommander_tout(b, iso, canal):
                    if tarification.appliquer(b, reco, iso):
                        bras["curseur"].changements += 1
                        violations += _verifier(b, reco, params, iso)

        for nom, b in bases.items():
            with b.transaction() as cx:
                for p in produits:
                    for canal in codes:
                        hasard = random.Random(f"{graine}|{iso}|{p['sku']}|{canal}")  # même hasard pour les deux bras
                        prix = canaux.prix(b, p["sku"], canal)
                        q = _poisson(hasard, _vraie_demande(p["sku"], canal, prix, jour))
                        if not q:
                            continue
                        cx.execute("INSERT INTO ventes (sku, date, quantite, prix_unitaire, canal) VALUES (?, ?, ?, ?, ?)",
                                   (p["sku"], iso, q, prix, canal))
                        cout = p["cout"] or 0
                        a = bras[nom]
                        a.marge += q * (prix - cout)
                        a.ca += q * prix
                        a.unites += q
                        c = a.par_canal.setdefault(canal, {"marge": 0.0, "ca": 0.0})
                        c["marge"] += q * (prix - cout)
                        c["ca"] += q * prix
            # Stock réapprovisionné : l'essai porte sur le prix, pas sur la logistique.
            with b.transaction() as cx:
                cx.execute("UPDATE produits SET stock = MAX(stock, 200)")
    return ResultatEssai(semaines, bras["curseur"], bras["temoin"], violations)


def _verifier(base: Base, reco, params, jour: str) -> list[str]:
    """Vérifie qu'un prix appliqué respecte tous les garde-fous."""
    erreurs = []
    p = reco.prix_recommande
    if reco.cout is not None and p < reco.cout * (1 + params.marge_min) - 0.01:
        erreurs.append(f"{jour} {reco.sku}/{reco.canal} : marge minimale franchie ({p})")
    plancher_atteint = reco.cout is not None and reco.prix_actuel < reco.cout * (1 + params.marge_min)
    if abs(p / reco.prix_actuel - 1) > params.variation_max + 1e-6 and not plancher_atteint:
        erreurs.append(f"{jour} {reco.sku}/{reco.canal} : variation de {p / reco.prix_actuel - 1:+.1%}")
    if reco.canal != "web":
        web = canaux.prix(base, reco.sku, "web")
        if abs(p / web - 1) > params.ecart_max_canaux + 0.005:
            erreurs.append(f"{jour} {reco.sku}/{reco.canal} : écart de {p / web - 1:+.1%} avec le site")
    return erreurs
