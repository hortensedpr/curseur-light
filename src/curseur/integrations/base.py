"""Contrat commun des intégrations, et synchronisation avec la base Curseur."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Protocol

from ..base import Base, contenance_depuis_nom


@dataclass
class Produit:
    sku: str
    nom: str
    prix: float
    categorie: str = ""
    stock: int | None = None
    ean: str = ""
    identifiant: str = ""   # identifiant propre au système (ex. id WooCommerce), pour publier les prix


@dataclass
class Vente:
    sku: str
    date: str               # AAAA-MM-JJ
    quantite: int
    prix_unitaire: float    # prix payé, remise déduite
    promo: bool = False
    canal: str = "web"


@dataclass
class BilanSynchro:
    produits: int = 0
    ventes: int = 0
    prix_publies: int = 0
    erreurs: list[str] = field(default_factory=list)


class Integration(Protocol):
    """Ce qu'un adaptateur doit savoir faire."""

    nom: str

    def lire_produits(self) -> Iterable[Produit]: ...

    def lire_ventes(self, depuis: str) -> Iterable[Vente]: ...

    def publier_prix(self, prix: dict[str, float]) -> list[str]:
        """Publie {sku: prix}. Renvoie la liste des erreurs (vide si tout est passé)."""
        ...


def synchroniser(base: Base, integration: Integration, depuis: str) -> BilanSynchro:
    """Importe produits et ventes depuis le système externe, sans écraser les coûts saisis dans Curseur."""
    bilan = BilanSynchro()
    with base.transaction() as cx:
        for p in integration.lire_produits():
            contenance, unite = contenance_depuis_nom(p.nom)
            cx.execute(
                """INSERT INTO produits (sku, nom, categorie, prix, stock, ean, handle, contenance, unite_contenance)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(sku) DO UPDATE SET nom = excluded.nom, categorie = excluded.categorie,
                     prix = excluded.prix, stock = COALESCE(excluded.stock, produits.stock),
                     ean = CASE WHEN excluded.ean != '' THEN excluded.ean ELSE produits.ean END,
                     handle = excluded.handle""",
                (p.sku, p.nom, p.categorie, p.prix, p.stock, p.ean, p.identifiant, contenance, unite))
            bilan.produits += 1
        cumul: dict[tuple, int] = {}
        for v in integration.lire_ventes(depuis):
            cle = (v.sku, v.date, round(v.prix_unitaire, 2), int(v.promo), v.canal)
            cumul[cle] = cumul.get(cle, 0) + v.quantite
        for (sku, jour, prix, promo, canal), quantite in cumul.items():
            cx.execute("""INSERT INTO ventes (sku, date, quantite, prix_unitaire, promo, canal) VALUES (?, ?, ?, ?, ?, ?)
                          ON CONFLICT(sku, date, prix_unitaire, promo, canal) DO UPDATE SET quantite = excluded.quantite""",
                       (sku, jour, quantite, prix, promo, canal))
            bilan.ventes += 1
    return bilan


def publier(base: Base, integration: Integration, canal: str = "web") -> BilanSynchro:
    """Publie les prix actuels de Curseur (canal donné) vers le système externe."""
    from .. import canaux
    prix = {p["sku"]: canaux.prix(base, p["sku"], canal) for p in base.produits()}
    erreurs = integration.publier_prix(prix)
    return BilanSynchro(prix_publies=len(prix) - len(erreurs), erreurs=erreurs)
