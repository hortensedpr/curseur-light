# Journal des versions

## 0.2.0 : omnicanal

- **Canaux de vente** : site et magasins, prix par canal, zones de prix, écart maximal avec le prix en ligne.
- **Cadence d'étiquetage** par magasin et seuil de changement en rayon ; **fiches d'étiquettes** à
  imprimer et **fichier pour étiquettes électroniques** (prix à l'unité de mesure).
- **Apprentissage automatique** : régression bayésienne en ligne par produit et par canal, mise à jour
  incrémentale, qualité mesurée par validation glissante, mode exploration (Thompson).
- **Prix de référence légal** des promotions (plus bas des 30 jours, par canal).
- **Intégrations** : exports de caisse (avec EAN), adaptateur API WooCommerce, API `/api/v1` avec clés hachées.
- **Banc d'essai** : marché simulé, Curseur contre prix fixes, vérification des garde-fous.
- Rapport hebdomadaire par canal, mode serveur pour les enseignes, migrations de schéma versionnées.
- Documentation : analyse des besoins, architecture, plan de déploiement.

## 0.1.0

- Prix dynamiques e-commerce, analyse concurrentielle, élasticité par rétrécissement, promotions,
  alertes, rapport hebdomadaire, app web locale, imports Shopify / WooCommerce.
