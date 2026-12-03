"""Stockage local des données, dans un seul fichier SQLite.

Choix de conception :

- **Tout reste sur la machine de l'utilisateur.** Pas de serveur distant,
  pas de compte, pas de télémétrie. C'est le premier niveau de sécurité.
- **Aucune donnée personnelle de client n'est stockée.** Les ventes sont
  enregistrées par produit et par jour ; les noms, e-mails et adresses des
  exports de commandes sont ignorés à l'import (voir ``imports.py``).
- **Requêtes paramétrées partout** : aucune valeur n'est collée dans le SQL.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS produits (
    sku       TEXT PRIMARY KEY,
    nom       TEXT NOT NULL,
    categorie TEXT NOT NULL DEFAULT '',
    cout      REAL,                 -- coût de revient unitaire HT
    prix      REAL NOT NULL,        -- prix de vente actuel TTC
    stock     INTEGER,
    prix_min  REAL,                 -- bornes fixées à la main (facultatives)
    prix_max  REAL,
    handle    TEXT NOT NULL DEFAULT '',   -- identifiant Shopify, pour l'export
    actif     INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS prix_concurrents (
    id         INTEGER PRIMARY KEY,
    sku        TEXT NOT NULL,
    concurrent TEXT NOT NULL,
    prix       REAL NOT NULL,
    date       TEXT NOT NULL,       -- AAAA-MM-JJ
    source     TEXT NOT NULL DEFAULT 'import',
    UNIQUE (sku, concurrent, date)
);
CREATE TABLE IF NOT EXISTS ventes (
    id            INTEGER PRIMARY KEY,
    sku           TEXT NOT NULL,
    date          TEXT NOT NULL,
    quantite      INTEGER NOT NULL,
    prix_unitaire REAL NOT NULL,    -- prix réellement payé, remise déduite
    promo         INTEGER NOT NULL DEFAULT 0,
    UNIQUE (sku, date, prix_unitaire, promo)
);
CREATE TABLE IF NOT EXISTS historique_prix (
    id      INTEGER PRIMARY KEY,
    sku     TEXT NOT NULL,
    date    TEXT NOT NULL,
    ancien  REAL NOT NULL,
    nouveau REAL NOT NULL,
    raison  TEXT NOT NULL DEFAULT '',
    auto    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS alertes (
    id      INTEGER PRIMARY KEY,
    date    TEXT NOT NULL,
    type    TEXT NOT NULL,
    sku     TEXT NOT NULL DEFAULT '',
    gravite TEXT NOT NULL,          -- info | attention | urgent
    message TEXT NOT NULL,
    lue     INTEGER NOT NULL DEFAULT 0,
    UNIQUE (date, type, sku)
);
CREATE TABLE IF NOT EXISTS sources (
    id     INTEGER PRIMARY KEY,
    type   TEXT NOT NULL,           -- scraping | api
    nom    TEXT NOT NULL,
    config TEXT NOT NULL            -- JSON
);
CREATE TABLE IF NOT EXISTS retours (
    id          INTEGER PRIMARY KEY,
    date        TEXT NOT NULL,
    page        TEXT NOT NULL DEFAULT '',
    note        INTEGER,
    commentaire TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS parametres (
    cle    TEXT PRIMARY KEY,
    valeur TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS i_ventes ON ventes (sku, date);
CREATE INDEX IF NOT EXISTS i_conc ON prix_concurrents (sku, date);
"""


def _migration_2_omnicanal(cx: sqlite3.Connection) -> None:
    """v0.2 : canaux de vente, prix par canal, ventes par canal, modèles appris, clés d'intégration."""
    cx.executescript("""
        CREATE TABLE canaux (
            code                 TEXT PRIMARY KEY,
            nom                  TEXT NOT NULL,
            type                 TEXT NOT NULL CHECK (type IN ('en_ligne', 'magasin')),
            zone                 TEXT NOT NULL DEFAULT '',
            frequence_etiquettes INTEGER NOT NULL DEFAULT 0,  -- jours minimum entre deux changements de prix
            actif                INTEGER NOT NULL DEFAULT 1
        );
        INSERT INTO canaux (code, nom, type) VALUES ('web', 'Boutique en ligne', 'en_ligne');
        CREATE TABLE prix_canaux (
            sku      TEXT NOT NULL,
            canal    TEXT NOT NULL,
            prix     REAL NOT NULL,
            date_maj TEXT NOT NULL,
            PRIMARY KEY (sku, canal)
        );
        CREATE TABLE ventes_v2 (
            id            INTEGER PRIMARY KEY,
            sku           TEXT NOT NULL,
            date          TEXT NOT NULL,
            quantite      INTEGER NOT NULL,
            prix_unitaire REAL NOT NULL,
            promo         INTEGER NOT NULL DEFAULT 0,
            canal         TEXT NOT NULL DEFAULT 'web',
            UNIQUE (sku, date, prix_unitaire, promo, canal)
        );
        INSERT INTO ventes_v2 (id, sku, date, quantite, prix_unitaire, promo, canal)
            SELECT id, sku, date, quantite, prix_unitaire, promo, 'web' FROM ventes;
        DROP TABLE ventes;
        ALTER TABLE ventes_v2 RENAME TO ventes;
        CREATE INDEX i_ventes ON ventes (sku, date);
        CREATE INDEX i_ventes_canal ON ventes (canal, sku, date);
        ALTER TABLE historique_prix ADD COLUMN canal TEXT NOT NULL DEFAULT 'web';
        ALTER TABLE produits ADD COLUMN contenance REAL;
        ALTER TABLE produits ADD COLUMN unite_contenance TEXT NOT NULL DEFAULT '';
        ALTER TABLE produits ADD COLUMN ean TEXT NOT NULL DEFAULT '';
        CREATE TABLE modeles (
            sku   TEXT NOT NULL,
            canal TEXT NOT NULL,
            stats TEXT NOT NULL,           -- statistiques suffisantes du modèle (JSON)
            PRIMARY KEY (sku, canal)
        );
        CREATE TABLE cles_integration (
            id       INTEGER PRIMARY KEY,
            nom      TEXT NOT NULL,
            empreinte TEXT NOT NULL UNIQUE, -- SHA-256 de la clé : la clé elle-même n'est jamais stockée
            creee    TEXT NOT NULL
        );
    """)
    # Contenance déduite du nom (« Café 250 g ») pour le prix au kilo des étiquettes.
    for sku, nom in cx.execute("SELECT sku, nom FROM produits").fetchall():
        quantite, unite = contenance_depuis_nom(nom)
        if quantite:
            cx.execute("UPDATE produits SET contenance = ?, unite_contenance = ? WHERE sku = ?", (quantite, unite, sku))


MIGRATIONS = [
    (2, _migration_2_omnicanal),
]
"""Évolutions du schéma, appliquées dans l'ordre, une seule fois (version dans ``PRAGMA user_version``)."""


def contenance_depuis_nom(nom: str) -> tuple[Optional[float], str]:
    """Contenance écrite dans le nom d'un produit.

    >>> contenance_depuis_nom("Café Éthiopie 250 g")
    (250.0, 'g')
    >>> contenance_depuis_nom("Huile d'olive 1,5 L")
    (1.5, 'l')
    >>> contenance_depuis_nom("Moulin manuel")
    (None, '')
    """
    import re
    trouve = re.search(r"(\d+(?:[.,]\d+)?)\s?(kg|g|mg|cl|ml|l)\b", nom, re.I)
    if not trouve:
        return None, ""
    return float(trouve.group(1).replace(",", ".")), trouve.group(2).lower()


@dataclass
class Parametres:
    """Règles de pricing réglables par l'utilisateur, avec des valeurs prudentes par défaut."""

    marge_min: float = 0.25            # marge minimale sur le coût (25 %)
    variation_max: float = 0.10        # un prix ne bouge pas de plus de 10 % d'un coup
    changement_min: float = 0.01       # en dessous de 1 %, on ne change rien
    objectif: str = "marge"            # marge | chiffre_affaires
    arrondi: str = "99"                # 99 (19,99) | 90 (19,90) | aucun
    rester_dans_fourchette: bool = True  # ne pas sortir de la fourchette concurrentielle
    mode_auto: bool = False            # False = l'utilisateur valide chaque prix
    seuil_alerte_concurrent: float = 0.10   # variation de prix concurrent qui déclenche une alerte
    seuil_ecart_concurrent: float = 0.15    # écart avec le concurrent le moins cher
    jours_couverture_rupture: int = 7
    jours_couverture_surstock: int = 90
    elasticite_defaut: float = -1.5
    # Omnicanal (v0.2)
    ecart_max_canaux: float = 0.05     # écart maximal entre le prix d'un magasin et le prix en ligne
    changement_min_magasin: float = 0.03  # en magasin, un changement doit valoir au moins 3 % (réétiquetage)
    exploration: bool = False          # tester des prix proches pour apprendre plus vite (échantillonnage de Thompson)

    @classmethod
    def depuis_dict(cls, d: dict) -> "Parametres":
        p = cls()
        for cle, valeur in d.items():
            if hasattr(p, cle):
                attendu = type(getattr(p, cle))
                setattr(p, cle, attendu(valeur) if attendu is not bool else bool(valeur))
        p.valider()
        return p

    def valider(self) -> None:
        if not 0 <= self.marge_min <= 5:
            raise ValueError("La marge minimale doit être comprise entre 0 et 500 %.")
        if not 0.01 <= self.variation_max <= 0.5:
            raise ValueError("La variation maximale doit être comprise entre 1 % et 50 %.")
        if self.objectif not in ("marge", "chiffre_affaires"):
            raise ValueError("Objectif inconnu : choisissez « marge » ou « chiffre_affaires ».")
        if self.arrondi not in ("99", "90", "aucun"):
            raise ValueError("Arrondi inconnu : « 99 », « 90 » ou « aucun ».")
        if self.elasticite_defaut >= 0:
            raise ValueError("L'élasticité par défaut doit être négative.")


class Base:
    """Accès à la base locale. Une instance par fichier."""

    def __init__(self, chemin: str | Path = ":memory:") -> None:
        self.chemin = str(chemin)
        self.cx = sqlite3.connect(self.chemin, check_same_thread=False)
        self.cx.row_factory = sqlite3.Row
        self.cx.execute("PRAGMA foreign_keys = ON")
        self.cx.executescript(SCHEMA)
        self._migrer()
        if self.chemin != ":memory:":
            Path(self.chemin).chmod(0o600)  # fichier lisible par son seul propriétaire

    def _migrer(self) -> None:
        version = self.cx.execute("PRAGMA user_version").fetchone()[0]
        for numero, migration in MIGRATIONS:
            if numero > version:
                with self.transaction() as cx:
                    migration(cx)
                    cx.execute(f"PRAGMA user_version = {int(numero)}")

    @property
    def version_schema(self) -> int:
        return self.cx.execute("PRAGMA user_version").fetchone()[0]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.cx
            self.cx.commit()
        except Exception:
            self.cx.rollback()
            raise

    def lignes(self, sql: str, *params: Any) -> list[dict]:
        return [dict(r) for r in self.cx.execute(sql, params).fetchall()]

    def ligne(self, sql: str, *params: Any) -> Optional[dict]:
        r = self.cx.execute(sql, params).fetchone()
        return dict(r) if r else None

    # --- Paramètres -------------------------------------------------------
    def parametres(self) -> Parametres:
        brut = {r["cle"]: json.loads(r["valeur"]) for r in self.lignes("SELECT cle, valeur FROM parametres")}
        return Parametres.depuis_dict(brut)

    def enregistrer_parametres(self, valeurs: dict) -> Parametres:
        p = Parametres.depuis_dict({**self.parametres().__dict__, **valeurs})
        with self.transaction() as cx:
            for cle, valeur in p.__dict__.items():
                cx.execute("INSERT OR REPLACE INTO parametres (cle, valeur) VALUES (?, ?)",
                           (cle, json.dumps(valeur)))
        return p

    # --- Produits ---------------------------------------------------------
    def produits(self, actifs_seulement: bool = True) -> list[dict]:
        sql = "SELECT * FROM produits" + (" WHERE actif = 1" if actifs_seulement else "") + " ORDER BY nom"
        return self.lignes(sql)

    def produit(self, sku: str) -> Optional[dict]:
        return self.ligne("SELECT * FROM produits WHERE sku = ?", sku)

    def changer_prix(self, sku: str, nouveau: float, date: str, raison: str = "", auto: bool = False) -> None:
        produit = self.produit(sku)
        if produit is None:
            raise ValueError(f"Produit inconnu : {sku}")
        if nouveau <= 0:
            raise ValueError("Le prix doit être positif.")
        with self.transaction() as cx:
            cx.execute("UPDATE produits SET prix = ? WHERE sku = ?", (nouveau, sku))
            cx.execute(
                "INSERT INTO historique_prix (sku, date, ancien, nouveau, raison, auto) VALUES (?, ?, ?, ?, ?, ?)",
                (sku, date, produit["prix"], nouveau, raison, int(auto)),
            )

    def tout_supprimer(self) -> None:
        """Efface toutes les données (droit à l'effacement, fin d'essai…)."""
        with self.transaction() as cx:
            for table in ("produits", "prix_concurrents", "ventes", "historique_prix", "alertes", "sources",
                          "retours", "parametres", "prix_canaux", "modeles", "cles_integration"):
                cx.execute(f"DELETE FROM {table}")  # noms de tables fixes, jamais saisis
            cx.execute("DELETE FROM canaux WHERE code != 'web'")
