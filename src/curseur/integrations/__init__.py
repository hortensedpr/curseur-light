"""Intégrations avec les systèmes existants : e-shop, caisses, étiquettes.

Chaque intégration est un **adaptateur** indépendant du cœur de Curseur
(voir ``base.Integration``). Pour brancher un nouveau logiciel, il suffit
d'écrire un adaptateur qui sait lire les produits et les ventes, et publier
des prix : rien d'autre ne change.

Adaptateurs fournis :

- ``woocommerce.WooCommerce`` : API REST de WooCommerce (produits, commandes, publication des prix) ;
- les exports de caisse et d'e-shop passent par ``curseur.imports`` (fichiers) ;
- ``etiquettes`` : fiches de changement d'étiquettes à imprimer et fichier pour étiquettes électroniques.

Les systèmes qui préfèrent pousser leurs données (ERP, caisse centralisée)
utilisent l'API d'intégration ``/api/v1`` du serveur, avec une clé dédiée.
"""
