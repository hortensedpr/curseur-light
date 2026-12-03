# Sécurité et protection des données

Curseur manipule des données sensibles pour un commerçant : marges, coûts, ventes. Sa conception
part d'un principe simple : **les données qui ne sortent pas ne peuvent pas fuiter.**

## Où sont les données ?

| Élément | Emplacement | Protection |
|---|---|---|
| Base de données | `~/.curseur/curseur.sqlite` (un seul fichier) | lisible par le seul utilisateur (droits 600) |
| Rapports | `~/.curseur/rapports/` | dossier lisible par le seul utilisateur (droits 700) |
| Clés d'API des services de veille, identifiants WooCommerce | variables d'environnement | **jamais enregistrées** sur disque par Curseur |
| Clés d'intégration (API `/api/v1`) | table `cles_integration` | seule l'**empreinte SHA-256** est stockée ; la clé n'est affichée qu'une fois, à sa création, et peut être révoquée |

Aucune donnée n'est envoyée à l'éditeur de Curseur ni à un tiers. Les seules connexions sortantes
sont celles que l'utilisateur configure lui-même : pages concurrentes et API de veille.

## Données personnelles (RGPD)

Curseur **n'a besoin d'aucune donnée personnelle**. À l'import d'un export de commandes Shopify ou
WooCommerce :

- seules 5 colonnes sont lues, d'après une liste blanche : date, référence produit, quantité, prix
  et remise ;
- les noms, e-mails, adresses, téléphones et numéros de commande sont ignorés **avant** tout
  enregistrement ;
- les ventes sont stockées regroupées par produit et par jour.

L'adaptateur WooCommerce et l'API d'intégration suivent la même règle : seules les lignes
d'articles (produit, quantité, prix, date, canal) sont lues.

Des tests automatiques vérifient qu'aucune de ces données n'arrive dans la base
(`test_import_commandes_sans_donnees_personnelles`). Le bouton **Tout effacer** supprime toutes
les données et tous les rapports.

## Application web locale

| Risque | Protection |
|---|---|
| Accès depuis le réseau | le serveur écoute uniquement sur `127.0.0.1` |
| Un site malveillant pilote l'app depuis le navigateur (CSRF) | jeton de session aléatoire de 256 bits, exigé sur chaque appel et comparé en temps constant |
| DNS rebinding | l'en-tête `Host` doit être `127.0.0.1` ou `localhost` |
| Injection de code via des données importées (XSS) | l'interface n'utilise jamais `innerHTML` ; Content-Security-Policy stricte, sans script en ligne ni externe |
| Intégration dans un cadre (clickjacking) | `frame-ancestors 'none'` et `X-Frame-Options: DENY` |
| Lecture de fichiers hors de l'app | chemins résolus et confinés au dossier de l'interface ; noms de rapports validés par expression régulière |
| Injection SQL | requêtes paramétrées partout |
| Fichiers énormes | requêtes limitées à 20 Mo |
| Fuite d'informations techniques | erreurs internes remplacées par un message générique ; aucun journal des requêtes |

| Accès des systèmes tiers | API `/api/v1` séparée : clé dédiée (révocable, stockée hachée), sans accès à l'interface ni aux réglages |

Ces protections sont vérifiées par `tests/test_donnees_et_app.py::test_securite` et
`tests/test_omnicanal.py::test_api_integration`.

## Mode serveur (enseignes)

Par défaut, Curseur n'écoute que sur la machine locale. En mode serveur
(`--hote 0.0.0.0 --nom-public prix.enseigne.local`) :

- placez-le **derrière un proxy HTTPS** de l'entreprise (le trafic contient des prix et des coûts) ;
- seuls les noms d'hôte déclarés avec `--nom-public` sont acceptés ;
- restreignez l'accès au réseau interne (pare-feu, VPN) ;
- sauvegardez quotidiennement le fichier de base de données.

## Collecte de prix concurrents

- **robots.txt respecté**, sans option pour le désactiver ;
- au moins **5 secondes** entre deux pages d'un même site ;
- agent utilisateur explicite, sans se faire passer pour un navigateur ;
- pages publiques uniquement : pas de connexion, pas de contournement de protection ;
- connexions **HTTPS obligatoires** pour les API de veille ;
- l'interface rappelle de vérifier les conditions d'utilisation du site avant d'activer une source.

## Signaler une faille

Écrivez à l'éditeur en décrivant le problème et la façon de le reproduire. Ne publiez pas la faille
avant qu'elle soit corrigée.
