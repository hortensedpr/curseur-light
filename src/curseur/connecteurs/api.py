"""Connecteur générique pour une API de veille prix qui renvoie du JSON.

Configuration (exemple) ::

    {
      "concurrent": "Kawa Express",
      "url": "https://api.veille-exemple.com/v1/prix?ref={sku}",
      "entetes": {"Authorization": "Bearer ${CLE_VEILLE}"},
      "chemin_prix": "data.offers.0.price",
      "skus": ["CAF-ETH-250", "CAF-COL-250"]
    }

- ``{sku}`` est remplacé par la référence du produit ;
- ``chemin_prix`` décrit où trouver le prix dans la réponse (clés séparées
  par des points, nombres pour les listes) ;
- **les clés d'API ne sont jamais écrites dans la base** : ``${CLE_VEILLE}``
  est lu dans les variables d'environnement au moment de l'appel.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator, Optional


def _telecharger(url: str, entetes: Optional[dict] = None) -> str:
    requete = urllib.request.Request(url, headers={"User-Agent": "Curseur/0.1", "Accept": "application/json",
                                                   **(entetes or {})})
    with urllib.request.urlopen(requete, timeout=20) as reponse:
        return reponse.read(2_000_000).decode("utf-8")


def valider(config: dict) -> None:
    if not config.get("concurrent"):
        raise ValueError("Indiquez le nom du concurrent.")
    if urllib.parse.urlparse(config.get("url", "")).scheme != "https":
        raise ValueError("L'adresse de l'API doit commencer par https:// (connexion chiffrée).")
    if "{sku}" not in config["url"]:
        raise ValueError("L'adresse doit contenir {sku}, remplacé par la référence du produit.")
    if not config.get("chemin_prix"):
        raise ValueError("Indiquez où se trouve le prix dans la réponse (chemin_prix).")
    if not config.get("skus"):
        raise ValueError("Listez les références à suivre (skus).")
    for valeur in (config.get("entetes") or {}).values():
        if len(str(valeur)) > 20 and "${" not in str(valeur):
            raise ValueError("Ne collez pas de clé d'API en clair : utilisez ${NOM_DE_VARIABLE} "
                             "et définissez la variable d'environnement.")


def _secrets(texte: str) -> str:
    """Remplace ${VARIABLE} par la variable d'environnement correspondante."""
    def remplacer(m: re.Match) -> str:
        if m.group(1) not in os.environ:
            raise ValueError(f"variable d'environnement {m.group(1)} non définie")
        return os.environ[m.group(1)]
    return re.sub(r"\$\{([A-Z0-9_]+)\}", remplacer, texte)


def lire_chemin(donnees: Any, chemin: str) -> Any:
    """Lit une valeur dans un JSON imbriqué, par un chemin pointé.

    >>> lire_chemin({"a": [{"b": 3}]}, "a.0.b")
    3
    """
    for morceau in chemin.split("."):
        donnees = donnees[int(morceau)] if isinstance(donnees, list) else donnees[morceau]
    return donnees


def collecter(config: dict, telecharger: Callable = _telecharger) -> Iterator[tuple[str, Optional[float], Optional[str]]]:
    for sku in config["skus"]:
        try:
            url = config["url"].replace("{sku}", urllib.parse.quote(sku))
            entetes = {k: _secrets(str(v)) for k, v in (config.get("entetes") or {}).items()}
            reponse = telecharger(url, entetes)
            prix = float(str(lire_chemin(json.loads(reponse), config["chemin_prix"])).replace(",", "."))
            yield (sku, prix, None) if prix > 0 else (sku, None, "prix nul ou négatif")
        except (KeyError, IndexError, TypeError):
            yield sku, None, f"prix introuvable au chemin « {config['chemin_prix']} »"
        except Exception as e:
            yield sku, None, f"appel impossible ({e})"
