"""Analyse du marché : où se situe mon prix face aux concurrents ?

Pour chaque produit, on prend le **dernier prix connu de chaque concurrent**
sur une fenêtre récente (14 jours par défaut), puis on en tire :

- le minimum, la médiane et le maximum du marché ;
- la position de mon prix (écart à la médiane, rang) ;
- une **fourchette compétitive** : la zone où se trouve la majorité du
  marché. Avec 3 concurrents ou plus, c'est l'intervalle entre le premier
  et le troisième quartile ; avec 1 ou 2 concurrents, on élargit de 3 % de
  part et d'autre, faute de mieux.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median, quantiles
from typing import Optional

from .base import Base


@dataclass
class Marche:
    """Situation concurrentielle d'un produit."""

    sku: str
    mon_prix: float
    prix: dict[str, float] = field(default_factory=dict)  # concurrent -> dernier prix
    minimum: Optional[float] = None
    mediane: Optional[float] = None
    maximum: Optional[float] = None
    fourchette: Optional[tuple[float, float]] = None

    @property
    def nb_concurrents(self) -> int:
        return len(self.prix)

    @property
    def ecart_mediane(self) -> Optional[float]:
        """Écart de mon prix à la médiane du marché, en % (+ = plus cher)."""
        if not self.mediane:
            return None
        return (self.mon_prix / self.mediane - 1) * 100

    @property
    def position(self) -> str:
        """Résumé en clair : « moins cher », « dans le marché », « plus cher »."""
        if not self.fourchette:
            return "pas de données"
        bas, haut = self.fourchette
        if self.mon_prix < bas:
            return "moins cher que le marché"
        if self.mon_prix > haut:
            return "plus cher que le marché"
        return "dans le marché"


def analyser(base: Base, sku: str, aujourd_hui: str, fenetre_jours: int = 14) -> Marche:
    produit = base.produit(sku)
    if produit is None:
        raise ValueError(f"Produit inconnu : {sku}")
    debut = (date.fromisoformat(aujourd_hui) - timedelta(days=fenetre_jours)).isoformat()
    lignes = base.lignes(
        """SELECT concurrent, prix FROM prix_concurrents p
           WHERE sku = ? AND date BETWEEN ? AND ?
             AND date = (SELECT MAX(date) FROM prix_concurrents q
                         WHERE q.sku = p.sku AND q.concurrent = p.concurrent AND q.date <= ?)""",
        sku, debut, aujourd_hui, aujourd_hui,
    )
    m = Marche(sku, produit["prix"], {l["concurrent"]: l["prix"] for l in lignes})
    valeurs = sorted(m.prix.values())
    if not valeurs:
        return m
    m.minimum, m.mediane, m.maximum = valeurs[0], median(valeurs), valeurs[-1]
    m.fourchette = fourchette_competitive(valeurs)
    return m


def fourchette_competitive(valeurs: list[float]) -> tuple[float, float]:
    """Zone de prix où se trouve l'essentiel du marché.

    >>> fourchette_competitive([10.0, 12.0, 14.0, 16.0])
    (11.5, 14.5)
    >>> fourchette_competitive([20.0])
    (19.4, 20.6)
    """
    valeurs = sorted(valeurs)
    if len(valeurs) >= 3:
        q1, _, q3 = quantiles(valeurs, n=4, method="inclusive")
        return round(q1, 2), round(q3, 2)
    return round(valeurs[0] * 0.97, 2), round(valeurs[-1] * 1.03, 2)
