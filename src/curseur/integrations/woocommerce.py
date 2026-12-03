"""Adaptateur WooCommerce (API REST v3).

Configuration, par variables d'environnement (jamais enregistrées par Curseur) :

    CURSEUR_WC_URL     adresse de la boutique, en https (ex. https://boutique.exemple.fr)
    CURSEUR_WC_CLE     clé client de l'API REST (WooCommerce › Réglages › Avancé › API REST)
    CURSEUR_WC_SECRET  secret client

Droits nécessaires : lecture des produits et des commandes ; écriture des
produits pour publier les prix. Les données des clients présentes dans les
commandes (nom, adresse…) ne sont jamais lues : seules les lignes d'articles
et la date de la commande sont utilisées.

⚠ Cet adaptateur suit la documentation publique de l'API REST v3 de
WooCommerce. Validez-le sur une boutique de test avant de l'utiliser en production.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.parse
import urllib.request
from typing import Callable, Iterator, Optional

from .base import Produit, Vente

Appel = Callable[[str, str, Optional[dict]], tuple[object, dict]]


class WooCommerce:
    nom = "WooCommerce"

    def __init__(self, url: Optional[str] = None, cle: Optional[str] = None, secret: Optional[str] = None,
                 appel: Optional[Appel] = None) -> None:
        self.url = (url or os.environ.get("CURSEUR_WC_URL", "")).rstrip("/")
        cle = cle or os.environ.get("CURSEUR_WC_CLE", "")
        secret = secret or os.environ.get("CURSEUR_WC_SECRET", "")
        if appel is None:
            if not self.url.startswith("https://"):
                raise ValueError("L'adresse de la boutique doit commencer par https:// (CURSEUR_WC_URL).")
            if not cle or not secret:
                raise ValueError("Clé ou secret d'API manquant (CURSEUR_WC_CLE, CURSEUR_WC_SECRET).")
        self._auth = "Basic " + base64.b64encode(f"{cle}:{secret}".encode()).decode()
        self._appel = appel or self._http
        self._identifiants: dict[str, int] = {}

    # --- HTTP ---------------------------------------------------------------
    def _http(self, methode: str, chemin: str, corps: Optional[dict] = None) -> tuple[object, dict]:
        requete = urllib.request.Request(
            f"{self.url}/wp-json/wc/v3/{chemin}", method=methode,
            data=json.dumps(corps).encode() if corps is not None else None,
            headers={"Authorization": self._auth, "Content-Type": "application/json", "User-Agent": "Curseur/0.2"})
        with urllib.request.urlopen(requete, timeout=30) as reponse:
            return json.load(reponse), dict(reponse.headers)

    def _pages(self, chemin: str, parametres: dict) -> Iterator[dict]:
        page = 1
        while True:
            donnees, entetes = self._appel("GET", f"{chemin}?{urllib.parse.urlencode({**parametres, 'per_page': 100, 'page': page})}", None)
            yield from donnees
            total = int(entetes.get("X-WP-TotalPages") or entetes.get("x-wp-totalpages") or 1)
            if page >= total or not donnees:
                break
            page += 1

    # --- Contrat Integration ------------------------------------------------
    def lire_produits(self) -> Iterator[Produit]:
        for p in self._pages("products", {"status": "publish"}):
            if not p.get("sku"):
                continue
            prix = p.get("regular_price") or p.get("price")
            if not prix:
                continue
            self._identifiants[p["sku"]] = p["id"]
            categorie = (p.get("categories") or [{}])[0].get("name", "")
            yield Produit(sku=p["sku"], nom=p.get("name", p["sku"]), prix=float(prix), categorie=categorie,
                          stock=p.get("stock_quantity"), ean=str(p.get("global_unique_id") or ""),
                          identifiant=str(p["id"]))

    def lire_ventes(self, depuis: str) -> Iterator[Vente]:
        for commande in self._pages("orders", {"after": f"{depuis}T00:00:00", "status": "completed,processing"}):
            jour = str(commande.get("date_created", ""))[:10]
            for ligne in commande.get("line_items", []):  # seules les lignes d'articles sont lues
                if not ligne.get("sku") or not ligne.get("quantity"):
                    continue
                quantite = int(ligne["quantity"])
                total, sous_total = float(ligne.get("total") or 0), float(ligne.get("subtotal") or 0)
                yield Vente(sku=ligne["sku"], date=jour, quantite=quantite,
                            prix_unitaire=round(total / quantite, 2) if quantite else 0.0,
                            promo=sous_total - total > 0.005, canal="web")

    def publier_prix(self, prix: dict[str, float]) -> list[str]:
        if not self._identifiants:
            list(self.lire_produits())
        erreurs, lot = [], []
        for sku, valeur in prix.items():
            if sku not in self._identifiants:
                erreurs.append(f"{sku} : produit introuvable dans WooCommerce")
                continue
            lot.append({"id": self._identifiants[sku], "regular_price": f"{valeur:.2f}"})
        for i in range(0, len(lot), 100):  # l'API accepte 100 mises à jour par lot
            reponse, _ = self._appel("POST", "products/batch", {"update": lot[i:i + 100]})
            for element in (reponse or {}).get("update", []):
                if element.get("error"):
                    erreurs.append(f"id {element.get('id')} : {element['error'].get('message', 'erreur')}")
        return erreurs
