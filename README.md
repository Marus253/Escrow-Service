# Escrow API

> Une API REST de séquestre pour encadrer les paiements entre acheteurs et vendeurs.

[![Python](https://img.shields.io/badge/Python-API%20backend-3776AB?logo=python&logoColor=white)](https://www.python.org/)

## About the project

Lors d'une transaction à distance, l'acheteur peut payer sans recevoir le bien ou le service attendu. Le vendeur, lui, peut livrer sans être certain d'être payé.

Escrow API a pour objectif de servir de tiers de confiance : les fonds sont conservés pendant la transaction, puis libérés au vendeur après confirmation de la réception ou à la suite d'une décision de médiation. En cas de litige, le médiateur peut décider d'une libération des fonds (`RELEASE`) ou d'un remboursement (`REFUND`).

**État important :** le dépôt contient actuellement une ébauche de structure, pas une API fonctionnelle. Les parcours décrits ci-dessous représentent le fonctionnement visé ; ils ne sont pas présentés comme déjà implémentés.

## How it works

Le schéma représente le parcours attendu. Il décrit le rôle de l'API dans le processus, pas des routes déjà disponibles.

```mermaid
sequenceDiagram
    actor Buyer as Acheteur
    participant API as Escrow API
    actor Seller as Vendeur
    actor Mediator as Médiateur

    Buyer->>API: Crée une transaction
    Buyer->>API: Finance la transaction
    Note over API: Fonds bloqués jusqu'à l'issue de la transaction
    API-->>Seller: Transaction financée
    Seller->>API: Signale la livraison et fournit une preuve
    API-->>Buyer: Livraison à confirmer
    alt Réception confirmée
        Buyer->>API: Confirme la réception
        API-->>Seller: Fonds libérés
    else Litige ouvert
        Buyer->>API: Ouvre un litige
        Mediator->>API: Examine le dossier et tranche
        alt Décision RELEASE
            API-->>Seller: Fonds libérés
        else Décision REFUND
            API-->>Buyer: Fonds remboursés
        end
    end
```

## User roles

| Rôle | Responsabilités prévues |
| --- | --- |
| **Buyer — Acheteur** | Créer et financer une transaction, confirmer la réception, annuler avant financement ou ouvrir un litige. |
| **Seller — Vendeur** | Consulter ses transactions, signaler une livraison avec une preuve ou un code, et ouvrir un litige. |
| **Mediator — Médiateur** | Consulter les transactions et les journaux d'audit, examiner les litiges et décider de `RELEASE` ou `REFUND`. |

## Transaction lifecycle

États et transitions cibles, à confirmer et à implémenter dans le projet :

```mermaid
stateDiagram-v2
    [*] --> PENDING: Transaction créée
    PENDING --> CANCELLED: Annulation avant financement
    PENDING --> FUNDED: Fonds reçus
    FUNDED --> DELIVERED: Livraison signalée
    DELIVERED --> RELEASED: Réception confirmée
    FUNDED --> DISPUTED: Litige ouvert
    DELIVERED --> DISPUTED: Litige ouvert
    DISPUTED --> RELEASED: Médiation — RELEASE
    DISPUTED --> REFUNDED: Médiation — REFUND
    RELEASED --> [*]
    REFUNDED --> [*]
    CANCELLED --> [*]
```

Les noms d'état du diagramme sont une proposition de documentation, pas des valeurs vérifiées dans le code actuel.

## Tech stack

Le stack annoncé pour le projet est :

- **Python** et **FastAPI** pour l'API REST ;
- **PostgreSQL 16** pour la persistance ;
- **Docker** et **Docker Compose** pour la conteneurisation et l'environnement local.

La configuration et les dépendances correspondantes ne sont pas encore renseignées dans le dépôt.

## Project architecture

L'arborescence existante est encore minimale. La structure ci-dessous est **indicative** et décrit une organisation possible, pas la structure actuellement présente :

```text
app/
├── core/       # Configuration et sécurité
├── db/         # Connexion et session de base de données
├── models/     # Modèles métier et persistance
├── routers/    # Routes HTTP de l'API
└── main.py     # Création de l'application FastAPI
```

Le dépôt contient déjà des fichiers correspondant à plusieurs de ces emplacements, mais ils sont vides pour le moment.

## Getting started

Le dépôt ne contient pas encore de fichier `compose.yaml` / `docker-compose.yml`, de `Dockerfile` ou de dépendances renseignées. Il n'existe donc pas encore de commande vérifiable pour démarrer l'application avec Docker Compose.

Pour le moment, le projet n'est pas exécutable localement à partir du dépôt. Les instructions de lancement seront ajoutées lorsque l'application et sa configuration Docker seront en place.

## Environment variables

Aucune variable d'environnement n'est actuellement définie dans le code ou la configuration du dépôt. Le fichier `.env` présent est vide ; aucun nom ni valeur n'est donc documenté ici.

## API documentation

L'application FastAPI n'est pas encore initialisée dans `app/main.py`. Les pages interactives ne sont donc pas disponibles dans l'état actuel du dépôt.

Lorsque l'application sera configurée avec la documentation FastAPI activée, les chemins habituels seront `/docs` (Swagger UI) et `/openapi.json` (schéma OpenAPI), sur l'hôte et le port définis pour le serveur.

## Security & auditability

Le séquestre implique des opérations sensibles : authentifier les parties, appliquer leurs permissions, éviter les transitions incompatibles et conserver une trace exploitable des décisions et des changements d'état.

Ces points font partie des exigences de conception du projet. Aucun mécanisme d'authentification, de gestion des rôles, de journal d'audit ou de traitement transactionnel n'est encore vérifiable dans le code présent. Ils devront être explicitement conçus et testés avant tout usage réel ; ce dépôt ne doit pas être utilisé pour gérer des fonds en production.

## Project status

**En démarrage — squelette non fonctionnel.** Le dépôt comporte une première arborescence Python et un descriptif du besoin, mais les fichiers applicatifs, les dépendances et la configuration d'exécution sont vides ou absents. Les fonctionnalités décrites dans ce README correspondent à la cible du projet, et non à des fonctionnalités implémentées.

## Contributing

Les contributions sont les bienvenues, en particulier pour poser les bases du modèle de données, des transitions d'état, des permissions et de la configuration locale.

Avant de proposer une modification :

1. Ouvrez une issue pour discuter d'un changement important ou d'une nouvelle fonctionnalité.
2. Créez une branche dédiée et gardez les changements ciblés.
3. Décrivez le comportement attendu et les vérifications effectuées dans votre pull request.

Aucune suite de tests ni convention de contribution n'étant encore configurée, indiquez clairement les vérifications manuelles réalisées.

---

Aucune licence n'est déclarée dans le dépôt pour le moment.
