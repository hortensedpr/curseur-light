"""Lecture de prix sur des pages produits publiques, avec des règles de prudence.

⚠ Avant d'activer une source : beaucoup de sites interdisent la collecte
automatique dans leurs conditions d'utilisation. Vérifiez-les, et préférez
l'import de fichiers ou une API de veille quand c'est possible. Ce module
applique quatre règles qui ne se désactivent pas :

1. **robots.txt est respecté** : une page interdite aux robots n'est pas lue ;
2. **rythme limité** : au moins 5 secondes entre deux pages d'un même site ;
3. **identification honnête** : l'agent utilisateur dit qui fait la requête ;
4. **pages publiques uniquement** : pas de connexion, pas de cookies, pas
   de contournement de protection (captcha, blocage) : en cas de refus, on
   s'arrête et on signale l'erreur.

Extraction du prix, dans cet ordre :

1. données structurées schema.org ``Product`` / ``Offer`` (JSON-LD), que la
   plupart des boutiques publient pour Google ;
2. balises meta ``product:price:amount`` ou ``itemprop="price"`` ;
3. une expression régulière fournie par l'utilisateur, en dernier recours.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from typing import Callable, Iterator, Optional

AGENT = "Curseur-veille-prix/0.1 (outil de veille tarifaire ; respecte robots.txt)"
PAUSE_PAR_DOMAINE = 5.0
TAILLE_MAX = 3_000_000  # on ne lit pas plus de 3 Mo par page


def _telecharger(url: str) -> str:
    requete = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(requete, timeout=20) as reponse:
        return reponse.read(TAILLE_MAX).decode(reponse.headers.get_content_charset() or "utf-8", "replace")


def valider(config: dict) -> None:
    if not config.get("concurrent"):
        raise ValueError("Indiquez le nom du concurrent.")
    pages = config.get("pages") or []
    if not pages:
        raise ValueError("Ajoutez au moins une page produit (sku + adresse).")
    for page in pages:
        url = page.get("url", "")
        if urllib.parse.urlparse(url).scheme not in ("http", "https") or not page.get("sku"):
            raise ValueError(f"Page invalide : {page}. Il faut un sku et une adresse en http(s).")
    if config.get("motif"):
        re.compile(config["motif"])


def autorise(url: str, telecharger: Callable[[str], str]) -> bool:
    """Vrai si robots.txt du site autorise notre agent à lire cette page."""
    morceaux = urllib.parse.urlparse(url)
    robots = f"{morceaux.scheme}://{morceaux.netloc}/robots.txt"
    analyseur = urllib.robotparser.RobotFileParser()
    try:
        analyseur.parse(telecharger(robots).splitlines())
    except Exception:
        return True  # pas de robots.txt : la convention est que tout est autorisé
    return analyseur.can_fetch(AGENT, url)


def extraire_prix(html: str, motif: Optional[str] = None) -> Optional[float]:
    """Trouve le prix d'un produit dans une page HTML.

    >>> extraire_prix('<script type="application/ld+json">{"@type":"Product","offers":{"@type":"Offer","price":"12.90"}}</script>')
    12.9
    >>> extraire_prix('<meta property="product:price:amount" content="8,50">')
    8.5
    """
    for bloc in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            prix = _prix_json_ld(json.loads(bloc))
        except (ValueError, TypeError):
            continue
        if prix:
            return prix
    for expression in (r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([^"\']+)',
                       r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']product:price:amount',
                       r'itemprop=["\']price["\'][^>]+content=["\']([^"\']+)'):
        trouve = re.search(expression, html, re.I)
        if trouve:
            return _nombre(trouve.group(1))
    if motif:
        trouve = re.search(motif, html, re.S)
        if trouve:
            return _nombre(trouve.group(1) if trouve.groups() else trouve.group(0))
    return None


def _prix_json_ld(donnees) -> Optional[float]:
    if isinstance(donnees, list):
        for element in donnees:
            prix = _prix_json_ld(element)
            if prix:
                return prix
        return None
    if not isinstance(donnees, dict):
        return None
    if "@graph" in donnees:
        return _prix_json_ld(donnees["@graph"])
    offres = donnees.get("offers")
    if offres is not None:
        offres = offres if isinstance(offres, list) else [offres]
        for offre in offres:
            for cle in ("price", "lowPrice"):
                if isinstance(offre, dict) and offre.get(cle) not in (None, ""):
                    return _nombre(str(offre[cle]))
    return None


def _nombre(texte: str) -> Optional[float]:
    texte = re.sub(r"[^\d,.]", "", texte)
    if "," in texte and "." in texte:
        texte = texte.replace(".", "").replace(",", ".") if texte.rfind(",") > texte.rfind(".") else texte.replace(",", "")
    else:
        texte = texte.replace(",", ".")
    try:
        valeur = float(texte)
    except ValueError:
        return None
    return valeur if valeur > 0 else None


def collecter(config: dict, telecharger: Callable[[str], str] = _telecharger,
              pause: float = PAUSE_PAR_DOMAINE) -> Iterator[tuple[str, Optional[float], Optional[str]]]:
    """Pour chaque page configurée : (sku, prix, erreur éventuelle)."""
    dernier_appel: dict[str, float] = {}
    for page in config["pages"]:
        url, sku = page["url"], page["sku"]
        domaine = urllib.parse.urlparse(url).netloc
        try:
            if not autorise(url, telecharger):
                yield sku, None, "page interdite aux robots par le site (robots.txt) : non lue"
                continue
            attente = dernier_appel.get(domaine, 0) + pause - time.monotonic()
            if attente > 0:
                time.sleep(attente)
            dernier_appel[domaine] = time.monotonic()
            prix = extraire_prix(telecharger(url), config.get("motif"))
            yield (sku, prix, None) if prix else (sku, None, "prix introuvable dans la page")
        except Exception as e:  # réseau, refus du site… : on signale et on passe à la suite
            yield sku, None, f"lecture impossible ({e.__class__.__name__})"
