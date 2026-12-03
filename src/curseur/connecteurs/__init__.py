"""Collecte automatique des prix concurrents.

Deux types de sources, configurées par l'utilisateur dans l'app :

- ``scraping`` : lecture de pages produits publiques (voir ``scraping.py``
  pour les règles de prudence appliquées) ;
- ``api`` : appel d'un service de veille prix qui renvoie du JSON.

Une source est un dictionnaire de configuration enregistré dans la table
``sources``. ``collecter`` les exécute toutes et enregistre les prix trouvés.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Optional

from ..base import Base
from . import api, scraping


@dataclass
class BilanCollecte:
    trouves: int = 0
    erreurs: list[str] = field(default_factory=list)


def collecter(base: Base, aujourd_hui: str, telecharger: Optional[Callable] = None,
              pause: float = scraping.PAUSE_PAR_DOMAINE) -> BilanCollecte:
    """Exécute toutes les sources configurées et enregistre les prix du jour."""
    bilan = BilanCollecte()
    for source in base.lignes("SELECT * FROM sources ORDER BY id"):
        config = json.loads(source["config"])
        module = scraping if source["type"] == "scraping" else api
        options = {"telecharger": telecharger} if telecharger else {}
        if module is scraping:
            options["pause"] = pause
        for sku, prix, erreur in module.collecter(config, **options):
            if erreur:
                bilan.erreurs.append(f"{source['nom']} / {sku} : {erreur}")
                continue
            with base.transaction() as cx:
                cx.execute(
                    """INSERT INTO prix_concurrents (sku, concurrent, prix, date, source) VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT(sku, concurrent, date) DO UPDATE SET prix = excluded.prix, source = excluded.source""",
                    (sku, config["concurrent"], prix, aujourd_hui, source["type"]),
                )
            bilan.trouves += 1
    return bilan


def ajouter_source(base: Base, type_: str, nom: str, config: dict) -> int:
    """Valide puis enregistre une source. Renvoie son identifiant."""
    if type_ not in ("scraping", "api"):
        raise ValueError("Type de source inconnu : « scraping » ou « api ».")
    (scraping if type_ == "scraping" else api).valider(config)
    with base.transaction() as cx:
        curseur = cx.execute("INSERT INTO sources (type, nom, config) VALUES (?, ?, ?)",
                             (type_, nom, json.dumps(config, ensure_ascii=False)))
    return curseur.lastrowid


def supprimer_source(base: Base, identifiant: int) -> None:
    with base.transaction() as cx:
        cx.execute("DELETE FROM sources WHERE id = ?", (identifiant,))
