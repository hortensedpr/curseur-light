# ● Curseur

**Le pricing omnicanal pour les commerçants : site et magasins, un prix juste et cohérent partout.**
Curseur surveille vos concurrents, apprend en continu le comportement d'achat de vos clients sur
chaque canal et vous dit quel prix afficher, en ligne comme en rayon, et pourquoi. Il tient compte
du coût de changement des étiquettes, prépare les fiches pour les magasins, calcule le prix de
référence légal de vos promotions et vous envoie chaque semaine un rapport avec trois actions.
Tout tourne sur votre infrastructure : vos données ne partent nulle part.

![Accueil : chiffres clés, alertes, opportunités de prix](docs/captures/accueil.png)
<sub>Captures réalisées avec la boutique de démonstration « Maison Arabica » (un site et trois magasins) : toutes les données sont **fictives**.</sub>

---

## Pour qui ?

| | PME omnicanale | Enseigne |
|---|---|---|
| Taille | 1 à 20 magasins + un site | 20 à 500 magasins + un site |
| Usage type | application locale clé en main, imports de fichiers | serveur interne, API d'intégration avec l'ERP et les caisses |
| Ce que Curseur apporte | savoir quoi faire, simplement | automatiser dans des règles, garder le contrôle, mesurer |


## Ce que fait Curseur

| Besoin | Ce que fait Curseur |
|---|---|
| **Se situer face au marché** | Prix concurrents par fichier, pages web ou API ; fourchette compétitive et position de chaque produit. |
| **Comprendre ses clients** | **Modèle d'apprentissage automatique par produit et par canal**, mis à jour à chaque vente : sensibilité au prix, tendance, effet du week-end. |
| **Un prix juste sur chaque canal** | Prix conseillé par canal, qui maximise la marge selon la demande du moment, toujours **dans vos garde-fous**. |
| **Cohérence site / magasins** | Écart maximal réglable entre le prix en rayon et le prix en ligne. Les zones de prix (ex. Paris +5 %) sont possibles. |
| **Réalité du magasin** | **Cadence d'étiquetage** par magasin (pas de changement trop fréquent sur étiquettes papier), seuil de changement plus élevé en rayon, **fiches d'étiquettes à changer** et fichier pour **étiquettes électroniques** (prix au kilo inclus). |
| **Promotions rentables et conformes** | Simulateur par canal : hausse de ventes nécessaire, meilleure remise, verdict, et **prix de référence légal** (plus bas des 30 derniers jours, art. L112-1-1 du Code de la consommation). |
| **Réagir vite** | Alertes : concurrent qui bouge, marge sous le minimum, rupture imminente, pic ou chute de la demande. |
| **Piloter** | Rapport hebdomadaire par canal, effet mesuré des changements de prix, **qualité des prévisions mesurée**, trois actions. |
| **S'intégrer** | Exports Shopify, WooCommerce et de caisse ; adaptateur **API WooCommerce** ; **API d'intégration** pour l'ERP, la caisse et le stock. |
| **Tester avant de déployer** | **Banc d'essai** : marché simulé, Curseur contre prix fixes, garde-fous vérifiés. |

![Prix par canal, raisons, et ce que le modèle a appris](docs/captures/prix.png)

## Démarrer

Il suffit de Python 3.9 ou plus récent, sans aucune autre dépendance.

```bash
pip install .
curseur lancer --demo     # essayer avec la boutique fictive (site + 3 magasins)
curseur lancer --demo --langue en   # la même démo, interface en anglais
curseur lancer            # votre commerce
```

1. **Canaux** : ajoutez vos magasins (zone, cadence d'étiquetage).
2. **Données › Importer** : catalogue (Shopify, WooCommerce ou CSV), commandes en ligne,
   **exports de caisse** (date, magasin, code article ou EAN, quantité, prix). Un magasin inconnu est
   créé automatiquement.
3. Ajoutez les **prix concurrents** : fichier, pages produits ou API de veille.
4. **Prix** : choisissez un canal, cochez les recommandations, appliquez.
5. **Exportez** vers le site, et **imprimez la fiche d'étiquettes** de chaque magasin (ou envoyez
   le fichier aux étiquettes électroniques).

### Automatiser

```bash
curseur promos --budget 1500      # quelles promos lancer ensemble avec 1 500 € de remise
curseur quotidien                 # chaque jour : collecte concurrents, alertes, prix automatiques si activés
curseur rapport                   # chaque lundi : rapport hebdomadaire
curseur woocommerce importer      # synchronisation avec WooCommerce (variables CURSEUR_WC_*)
curseur woocommerce publier
```

### Brancher vos systèmes (API d'intégration)

Créez une clé dans **Réglages › Intégration**, puis :

```http
POST /api/v1/ventes          {"ventes": [{"sku": "CAF-ETH-250", "date": "2026-11-20", "quantite": 3, "prix_unitaire": 9.9, "canal": "lyon"}]}
POST /api/v1/stocks          {"stocks": [{"sku": "CAF-ETH-250", "stock": 42}]}
GET  /api/v1/prix?canal=lyon
GET  /api/v1/recommandations?canal=web
Authorization: Bearer cur_…
```

Pour un serveur d'entreprise :
`curseur lancer --hote 0.0.0.0 --nom-public prix.enseigne.local`, derrière le proxy HTTPS de
l'entreprise. Voir [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## L'apprentissage automatique

Pour chaque produit et chaque canal, Curseur apprend :

```text
ln(ventes du jour) = niveau + élasticité × ln(prix relatif) + tendance × temps + effet samedi + effet dimanche
```

C'est une **régression bayésienne en ligne** :

- **en ligne** : le modèle ne garde que des statistiques résumées, et chaque nouvelle journée de
  ventes s'y ajoute en environ 1 ms, sans relire l'historique. L'apprentissage est continu ;
- **bayésienne** : il part de la sensibilité au prix de la catégorie (estimée par rétrécissement)
  et les données la corrigent. Un produit récent n'a jamais de valeurs absurdes, et le modèle
  donne son incertitude (par exemple -1,75 ± 0,50) ;
- **explicable** : chaque coefficient a un sens métier et s'affiche dans l'interface ;
- **exploration** (option) : l'échantillonnage de Thompson teste des prix proches, dans les
  garde-fous, pour apprendre plus vite là où le modèle est le moins sûr.

**Qualité mesurée, pas promise.** Le modèle est évalué par **validation glissante** : on l'entraîne
jusqu'à une date, il prévoit les 4 semaines suivantes qu'il n'a jamais vues, et on répète sur
4 périodes. Sur la démo, l'erreur sur les ventes hebdomadaires est de **21 %**, contre **24 %**
pour une méthode naïve, soit environ 12 % d'erreur en moins. L'élasticité estimée est à environ
0,35 près de la vraie valeur simulée. L'application affiche cette mesure sur vos propres données.

## Tester avant de déployer

```bash
curseur banc-essai --semaines 12
```

Le banc d'essai simule un marché dont on connaît la vraie demande et fait vivre deux commerces
identiques : l'un piloté par Curseur, l'autre à prix fixes. Les deux reçoivent **le même hasard**
(mêmes tirages, jour par jour), donc l'écart mesure la stratégie, pas la chance. Résultat sur la démo :

| 12 semaines | Marge | Chiffre d'affaires | Changements de prix | Garde-fous franchis |
|---|---|---|---|---|
| Curseur | **+1,9 %** par rapport aux prix fixes | −1,1 % | 151 | **0** |

Ce gain est modeste, sur un marché simulé stable. Il ne remplace pas un pilote réel sur quelques magasins.

## Sécurité et confidentialité

Curseur ne collecte **aucune donnée personnelle de client** : les colonnes nominatives des exports
sont ignorées, et l'adaptateur WooCommerce ne lit que les lignes d'articles. Tout est stocké
localement. L'interface est protégée par un jeton de session, l'API d'intégration par des clés
stockées uniquement sous forme d'empreinte, et les secrets tiers restent dans des variables
d'environnement. Détails dans [SECURITE.md](SECURITE.md).

## Qualité

```bash
pip install ".[dev]" && pytest
```

Il y a **62 tests** : moteur, apprentissage (y compris l'égalité stricte entre apprentissage
incrémental et complet), migrations depuis la v0.1, cohérence entre canaux, cadence d'étiquetage,
prix de référence légal, imports de caisse, adaptateur WooCommerce simulé, API d'intégration,
sécurité HTTP et banc d'essai sans violation.

## Évolutivité

- **Migrations versionnées** : une base v0.1 est mise à niveau automatiquement.
- **Adaptateurs interchangeables** : brancher une caisse ou une plateforme, c'est ajouter un fichier
  dans `integrations/`.
- **Montée en charge** : SQLite jusqu'à environ 2 000 produits × 20 canaux, puis PostgreSQL derrière la
  même interface (`Base`).

## Limites connues

- Les recommandations sont des estimations : elles sont d'autant plus fiables que les prix ont
  varié par le passé.
- L'adaptateur WooCommerce suit la documentation publique de l'API REST v3. Il est testé contre une
  API simulée, à valider sur une boutique de test. Shopify passe par les fichiers d'export
  (connexion directe prévue).
- La collecte sur des sites concurrents dépend de leurs conditions d'utilisation.


---

© 2026 Hortense Duperray. Tous droits réservés.
