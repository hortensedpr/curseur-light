# Architecture de Curseur

Curseur est organisé en **couches indépendantes**. Les sources de données entrent par des
adaptateurs, le cœur calcule, et les décisions ressortent vers la boutique, les caisses ou les
étiquettes. Changer de logiciel de caisse ou de base de données ne touche pas au cœur.

```mermaid
flowchart LR
  subgraph Entrées["Adaptateurs d'entrée"]
    F[Fichiers<br/>Shopify · WooCommerce · CSV]
    C[Export de caisse<br/>tickets par magasin]
    W[API WooCommerce]
    I[API d'intégration<br/>ERP · caisse · stock]
    V[Veille concurrence<br/>fichier · pages · API]
  end
  subgraph Coeur["Cœur de Curseur"]
    B[(Base locale<br/>SQLite)]
    M[Marché<br/>fourchette compétitive]
    D[Demande<br/>tendance · saisonnalité]
    A[Apprentissage<br/>modèle bayésien par canal]
    T[Tarification omnicanale<br/>garde-fous · cohérence · étiquetage]
    P[Promotions<br/>simulation · prix de référence 30 j]
    L[Alertes]
    R[Rapports]
  end
  subgraph Sorties["Sorties"]
    U[Interface web locale]
    X[Exports e-shop]
    E[Étiquettes<br/>fiches papier · fichier pour étiquettes électroniques]
    K[API : prix publiés]
  end
  F & C & W & I & V --> B
  B --> M & D & A
  M & D & A --> T
  T --> P & L & R
  T --> U & X & E & K
```

## Modules

| Module | Rôle | Dépend de |
|---|---|---|
| `base.py` | stockage SQLite, schéma, **migrations versionnées**, paramètres | — |
| `canaux.py` | canaux de vente (site, magasins), prix par canal, prix de référence légal | base |
| `imports.py` | fichiers e-shop et caisse, détection du format, filtrage des données personnelles | base |
| `marche.py` | fourchette compétitive, position | base |
| `demande.py` | tendance, vélocité, saisonnalité, élasticité par rétrécissement | base |
| `apprentissage.py` | **modèle de demande bayésien en ligne** par produit et par canal, prévision, précision mesurée, exploration | base, demande |
| `tarification.py` | recommandation par canal, garde-fous, cohérence entre canaux, cadence d'étiquetage | marché, demande, apprentissage, canaux |
| `promotions.py` | simulation, meilleure remise, prix de référence sur 30 jours | demande, canaux |
| `alertes.py`, `rapports.py` | surveillance et reporting par canal | tous les modules de calcul |
| `integrations/` | adaptateurs interchangeables : caisse, WooCommerce, étiquettes | base, canaux |
| `connecteurs/` | collecte des prix concurrents | base |
| `serveur.py`, `web/` | interface locale et API d'intégration | tous |
| `simulation.py` | **banc d'essai** : marché simulé, comparaison avec des prix fixes | tarification, apprentissage |

## Principes de conception

1. **Le cœur ne connaît aucun fournisseur.** Une intégration est un adaptateur qui sait lire les
   produits, les ventes et les stocks, et publier des prix (`integrations/base.py`). Ajouter une
   caisse ou une plateforme, c'est ajouter un fichier.
2. **Le calcul est déterministe et testable.** La date du jour est injectée, et l'aléatoire
   (simulation, exploration) utilise des graines fixes.
3. **Les données évoluent sans casse.** Chaque modification du schéma est une migration numérotée,
   appliquée une seule fois, au démarrage. Une base créée en v0.1 est mise à niveau
   automatiquement.
4. **Explicable d'abord.** Chaque prix conseillé porte ses raisons. Le modèle d'apprentissage est
   une régression lisible (élasticité, tendance, effet week-end), pas une boîte noire.
5. **Sûr par défaut.** Le mode manuel est actif au départ, l'exploration est désactivée, et le
   serveur n'écoute que sur la machine locale.

## Montée en charge

| Taille | Configuration conseillée |
|---|---|
| Jusqu'à environ 2 000 produits × 20 canaux | installation locale, SQLite (environ 4 ms de calcul par produit et par canal) |
| Enseigne, plusieurs utilisateurs | serveur interne : `curseur lancer --hote 0.0.0.0 --nom-public prix.enseigne.local`, derrière un proxy HTTPS de l'entreprise |
| Au-delà | même code, base PostgreSQL : l'accès aux données passe par `Base`, seul point à adapter. Calcul des recommandations par lots, parallélisable par catégorie |

## Sécurité

Voir [SECURITE.md](../SECURITE.md). En résumé : aucune donnée client, serveur local par défaut,
jeton de session pour l'interface, clé d'intégration stockée sous forme hachée, clés d'API tierces
en variables d'environnement, CSP stricte, requêtes SQL paramétrées.
