"""Boutique de démonstration FICTIVE : « Maison Arabica », café et thé en ligne.

Tout est inventé : produits, coûts, ventes, concurrents. Les données sont
simulées pour faire apparaître chaque fonction de Curseur :

- des changements de prix passés, pour estimer la sensibilité au prix ;
- des promotions passées, pour mesurer leur effet réel ;
- un site et trois magasins (dont un équipé d'étiquettes électroniques, en
  zone Paris avec des prix 5 % plus élevés), chacun avec ses habitudes
  d'achat : les clients en magasin sont un peu moins sensibles au prix ;
- trois concurrents, dont un qui vient de baisser fortement un prix ;
- un produit presque en rupture, un en surstock, un vendu sous la marge
  minimale, un dont la demande s'emballe cette semaine.

Le générateur est déterministe (graine fixe) : mêmes paramètres, mêmes données.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

from .base import Base, contenance_depuis_nom

CONCURRENTS = ("Brûlerie du Nord", "Kawa Express", "Le Comptoir à Thé")

# sku, nom, catégorie, coût, prix de référence, ventes/jour au prix de référence, élasticité « réelle »
CATALOGUE = [
    ("CAF-ETH-250", "Café Éthiopie Yirgacheffe 250 g", "Café en grains", 4.10, 9.90, 6.0, -1.8),
    ("CAF-COL-250", "Café Colombie Huila 250 g", "Café en grains", 3.60, 8.90, 7.5, -2.0),
    ("CAF-BRE-250", "Café Brésil Cerrado 250 g", "Café en grains", 3.10, 7.90, 8.0, -2.2),
    ("CAF-GUA-250", "Café Guatemala Antigua 250 g", "Café en grains", 4.30, 10.50, 4.0, -1.6),
    ("CAF-KEN-250", "Café Kenya AA 250 g", "Café en grains", 5.20, 12.90, 3.0, -1.4),
    ("CAF-DEC-250", "Café décaféiné 250 g", "Café en grains", 4.00, 9.50, 2.5, -1.5),
    ("CAF-ESP-1KG", "Mélange Espresso 1 kg", "Café en grains", 11.50, 27.90, 3.5, -2.4),
    ("MOU-MAI-250", "Café moulu Maison 250 g", "Café moulu", 2.90, 6.90, 9.0, -2.1),
    ("MOU-FIL-250", "Café moulu Filtre doux 250 g", "Café moulu", 2.70, 6.50, 6.5, -2.3),
    ("MOU-ITA-250", "Café moulu Italien corsé 250 g", "Café moulu", 3.00, 7.20, 5.0, -2.0),
    ("THE-EAR-100", "Thé noir Earl Grey 100 g", "Thé", 2.40, 7.50, 5.0, -1.3),
    ("THE-SEN-100", "Thé vert Sencha 100 g", "Thé", 3.10, 8.90, 4.0, -1.2),
    ("THE-MAT-030", "Matcha cérémonie 30 g", "Thé", 7.80, 18.90, 2.0, -1.1),
    ("THE-ROO-100", "Rooibos vanille 100 g", "Thé", 2.00, 6.90, 3.5, -1.5),
    ("THE-CHA-100", "Chaï épicé 100 g", "Thé", 2.60, 7.90, 3.0, -1.4),
    ("THE-JAS-100", "Thé au jasmin 100 g", "Thé", 2.90, 8.50, 2.5, -1.3),
    ("ACC-V60-01", "Dripper V60 céramique", "Accessoires", 9.50, 24.90, 1.2, -1.0),
    ("ACC-MOU-01", "Moulin manuel acier", "Accessoires", 18.00, 39.90, 0.8, -1.2),
    ("ACC-FIL-100", "Filtres papier x100", "Accessoires", 1.90, 5.90, 4.0, -1.6),
    ("ACC-TAS-02", "Lot de 2 tasses espresso", "Accessoires", 6.20, 16.90, 1.0, -1.3),
    ("ACC-BOU-01", "Bouilloire col de cygne", "Accessoires", 26.00, 59.90, 0.5, -1.0),
    ("ACC-BAL-01", "Balance de précision", "Accessoires", 11.00, 24.90, 0.7, -1.4),
]

# Canaux : code, nom, part des ventes par rapport au site, sensibilité au prix relative, cadence d'étiquetage
CANAUX = [
    ("web", "Boutique en ligne", 1.0, 1.0, 0),
    ("lyon", "Magasin Lyon Croix-Rousse", 0.45, 0.75, 7),
    ("bordeaux", "Magasin Bordeaux Chartrons", 0.35, 0.75, 7),
    ("paris-marais", "Magasin Paris Marais", 0.5, 0.7, 0),   # équipé d'étiquettes électroniques
]
JOURS_WEB = [0.85, 0.9, 0.95, 1.0, 1.1, 1.25, 0.95]          # lundi → dimanche
JOURS_MAGASIN = [0.7, 0.8, 0.85, 0.9, 1.1, 1.6, 0.35]        # le samedi porte le magasin

# Situations mises en scène pour la démo
RUPTURE, SURSTOCK, SOUS_MARGE, PIC, BAISSE_CONCURRENT = (
    "THE-MAT-030", "ACC-TAS-02", "MOU-FIL-250", "CAF-KEN-250", "CAF-COL-250")


def _poisson(hasard: random.Random, lam: float) -> int:
    seuil, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= hasard.random()
        if p <= seuil:
            return k
        k += 1


def ean_interne(n: int) -> str:
    """Code-barres EAN-13 fictif à usage interne (préfixe 200), clé de contrôle valide.

    >>> ean_interne(1)
    '2000000000015'
    """
    corps = f"200{n:09d}"
    somme = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(corps))
    return corps + str((10 - somme % 10) % 10)


def charger(base: Base, fin: str, jours: int = 182, graine: int = 7, avec_magasins: bool = True,
            langue: str = "fr") -> None:
    """Remplit la base avec la boutique fictive, ventes jusqu'à la date ``fin`` incluse.

    Avec ``langue="en"``, mêmes chiffres, mais noms de produits, catégories, magasins
    et concurrents en anglais (boutique de démo pour un public anglophone)."""
    hasard = random.Random(graine)
    fin_d = date.fromisoformat(fin)
    debut = fin_d - timedelta(days=jours - 1)
    canaux_demo = CANAUX if avec_magasins else CANAUX[:1]

    with base.transaction() as cx:
        for code, nom, _, _, frequence in canaux_demo[1:]:
            cx.execute("INSERT OR REPLACE INTO canaux (code, nom, type, zone, frequence_etiquettes) VALUES (?, ?, 'magasin', ?, ?)",
                       (code, nom, "Paris" if code == "paris-marais" else "Régions", frequence))
        for numero, (sku, nom, cat, cout, prix_ref, rythme, e) in enumerate(CATALOGUE, start=1):
            # 2 à 4 changements de prix passés : ils permettent d'estimer la sensibilité au prix.
            changements = sorted(hasard.sample(range(20, jours - 30), hasard.randint(2, 4)))
            niveaux = [prix_ref * hasard.choice([0.88, 0.93, 1.0, 1.07, 1.12]) for _ in changements] + [prix_ref]
            promos = set()
            if cat != "Accessoires":
                for _ in range(hasard.randint(1, 2)):
                    j0 = hasard.randrange(15, jours - 25)
                    promos.update(range(j0, j0 + 7))
            remise = hasard.choice([0.15, 0.2, 0.25])

            prix_courant = niveaux[0]
            for j in range(jours):
                for k, c in enumerate(changements):
                    if j == c:
                        prix_courant = niveaux[k + 1]
                jour = debut + timedelta(days=j)
                en_promo = j in promos
                prix_paye = round(prix_courant * (1 - remise), 2) if en_promo else round(prix_courant, 2)
                tendance = 1 + 0.15 * j / jours
                for code, _, part, sensibilite, _ in canaux_demo:
                    majoration = 1.05 if code == "paris-marais" else 1.0
                    prix_canal = round(prix_paye * majoration, 2)
                    profil = JOURS_WEB if code == "web" else JOURS_MAGASIN
                    lam = rythme * part * profil[jour.weekday()] * tendance * (prix_canal / (prix_ref * majoration)) ** (e * sensibilite)
                    if en_promo:
                        lam *= 1.25  # l'affichage « promo » attire en plus de la baisse de prix
                    if sku == PIC and j >= jours - 7:
                        lam *= 2.3
                    q = _poisson(hasard, lam)
                    if q:
                        cx.execute("INSERT INTO ventes (sku, date, quantite, prix_unitaire, promo, canal) VALUES (?, ?, ?, ?, ?, ?)",
                                   (sku, jour.isoformat(), q, prix_canal, int(en_promo), code))
                if j in changements:
                    k = changements.index(j)
                    ancien = niveaux[k]
                    for code, *_ in canaux_demo:
                        m = 1.05 if code == "paris-marais" else 1.0
                        cx.execute("INSERT INTO historique_prix (sku, date, ancien, nouveau, raison, canal) VALUES (?, ?, ?, ?, ?, ?)",
                                   (sku, jour.isoformat(), round(ancien * m, 2), round(prix_courant * m, 2), "changement manuel", code))

            prix_actuel = round(prix_courant, 2)
            if sku == SOUS_MARGE:
                prix_actuel = round(cout * 1.12, 2)  # vendu sous la marge minimale de 25 %
            volume = sum(part for _, _, part, _, _ in canaux_demo)
            stock = {RUPTURE: 6, SURSTOCK: 220 * volume}.get(sku, int(rythme * volume * hasard.uniform(25, 60)) + 5)
            contenance, unite = contenance_depuis_nom(nom)
            cx.execute("INSERT INTO produits (sku, nom, categorie, cout, prix, stock, handle, ean, contenance, unite_contenance) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (sku, nom, cat, cout, prix_actuel, int(stock), sku.lower(), ean_interne(numero), contenance, unite))
            if avec_magasins:
                cx.execute("INSERT INTO prix_canaux (sku, canal, prix, date_maj) VALUES (?, 'paris-marais', ?, ?)",
                           (sku, round(prix_actuel * 1.05, 2), debut.isoformat()))

            # Concurrents : un relevé par semaine, prix autour du nôtre.
            vendeurs = CONCURRENTS[:2] if cat != "Thé" else CONCURRENTS[1:]
            if sku in (SURSTOCK, "ACC-BAL-01"):
                vendeurs = CONCURRENTS[:1]
            for v in vendeurs:
                niveau = prix_ref * hasard.uniform(0.9, 1.15)
                for s in range(0, 84, 7):
                    jour = fin_d - timedelta(days=84 - s)
                    if hasard.random() < 0.2:
                        niveau *= hasard.uniform(0.95, 1.05)
                    cx.execute("INSERT INTO prix_concurrents (sku, concurrent, prix, date, source) VALUES (?, ?, ?, ?, 'démo')",
                               (sku, v, round(niveau, 2), jour.isoformat()))
                prix_final = niveau * (0.8 if sku == BAISSE_CONCURRENT and v == CONCURRENTS[0] else 1)
                cx.execute("INSERT INTO prix_concurrents (sku, concurrent, prix, date, source) VALUES (?, ?, ?, ?, 'démo')",
                           (sku, v, round(prix_final, 2), (fin_d - timedelta(days=1)).isoformat()))
    if langue == "en":
        traduire_en_anglais(base)


NOMS_EN = {
    "CAF-ETH-250": "Ethiopia Yirgacheffe coffee beans 250 g", "CAF-COL-250": "Colombia Huila coffee beans 250 g",
    "CAF-BRE-250": "Brazil Cerrado coffee beans 250 g", "CAF-GUA-250": "Guatemala Antigua coffee beans 250 g",
    "CAF-KEN-250": "Kenya AA coffee beans 250 g", "CAF-DEC-250": "Decaf coffee beans 250 g",
    "CAF-ESP-1KG": "Espresso blend 1 kg", "MOU-MAI-250": "House ground coffee 250 g",
    "MOU-FIL-250": "Mild filter ground coffee 250 g", "MOU-ITA-250": "Strong Italian ground coffee 250 g",
    "THE-EAR-100": "Earl Grey black tea 100 g", "THE-SEN-100": "Sencha green tea 100 g",
    "THE-MAT-030": "Ceremonial matcha 30 g", "THE-ROO-100": "Vanilla rooibos 100 g",
    "THE-CHA-100": "Spiced chai 100 g", "THE-JAS-100": "Jasmine tea 100 g",
    "ACC-V60-01": "Ceramic V60 dripper", "ACC-MOU-01": "Steel hand grinder", "ACC-FIL-100": "Paper filters x100",
    "ACC-TAS-02": "Set of 2 espresso cups", "ACC-BOU-01": "Gooseneck kettle", "ACC-BAL-01": "Precision scale",
}
CATEGORIES_EN = {"Café en grains": "Coffee beans", "Café moulu": "Ground coffee", "Thé": "Tea", "Accessoires": "Accessories"}
CANAUX_EN = {"web": "Online store", "lyon": "Manchester Northern Quarter store",
             "bordeaux": "Bristol Clifton store", "paris-marais": "London Shoreditch store"}
ZONES_EN = {"Paris": "London", "Régions": "Regions"}
CONCURRENTS_EN = {"Brûlerie du Nord": "Northern Roasters", "Kawa Express": "Kawa Express", "Le Comptoir à Thé": "The Tea Counter"}
BOUTIQUE_DEMO = {"fr": "Maison Arabica (démo fictive)", "en": "Arabica House (sample demo)"}


def traduire_en_anglais(base: Base) -> None:
    """Renomme la boutique de démo en anglais, sans toucher aux chiffres."""
    with base.transaction() as cx:
        for sku, nom in NOMS_EN.items():
            cx.execute("UPDATE produits SET nom = ? WHERE sku = ?", (nom, sku))
        for fr, en in CATEGORIES_EN.items():
            cx.execute("UPDATE produits SET categorie = ? WHERE categorie = ?", (en, fr))
        for code, nom in CANAUX_EN.items():
            cx.execute("UPDATE canaux SET nom = ? WHERE code = ?", (nom, code))
        for fr, en in ZONES_EN.items():
            cx.execute("UPDATE canaux SET zone = ? WHERE zone = ?", (en, fr))
        for fr, en in CONCURRENTS_EN.items():
            cx.execute("UPDATE prix_concurrents SET concurrent = ? WHERE concurrent = ?", (en, fr))
