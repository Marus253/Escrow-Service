# Escrow API

> API REST de séquestre pour encadrer les paiements entre acheteurs et vendeurs.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

## À propos

Dans une transaction à distance, l'acheteur peut payer sans recevoir le bien ou le service attendu. Le vendeur, de son côté, peut livrer sans garantie d'être payé.

Escrow API a pour objectif de servir de tiers de confiance : les fonds sont bloqués pendant la transaction, puis libérés au vendeur après confirmation de la réception ou à la suite d'une décision de médiation. En cas de litige, le médiateur peut décider d'une libération (`RELEASE`) ou d'un remboursement (`REFUND`).

> **État du projet :** le dépôt contient actuellement un squelette, pas une API fonctionnelle. Les parcours, règles métier et exigences de ce README décrivent le MVP visé ; ils ne sont pas présentés comme déjà implémentés.

## Fonctionnement prévu

Ce parcours décrit le rôle attendu de l'API. Il ne correspond pas à des endpoints actuellement disponibles.

```mermaid
sequenceDiagram
    actor Buyer as Acheteur
    participant API as Escrow API
    actor Seller as Vendeur
    actor Mediator as Médiateur

    Buyer->>API: Crée un escrow
    Buyer->>API: Demande le financement
    API-->>Buyer: Attend la confirmation du dépôt
    Note over API: Le financement est confirmé — fonds bloqués
    API-->>Seller: Transaction financée
    Seller->>API: Signale la livraison avec preuve ou code
    API-->>Buyer: Livraison à confirmer
    alt Réception confirmée
        Buyer->>API: Confirme la réception
        API-->>Seller: Fonds libérés
    else Litige ouvert par une partie
        Buyer->>API: Ouvre un litige
        Mediator->>API: Examine le dossier et motive sa décision
        alt Décision RELEASE
            API-->>Seller: Fonds libérés
        else Décision REFUND
            API-->>Buyer: Fonds remboursés
        end
    end
```

Le dépôt de fonds est destiné à être simulé dans le MVP, sans intégration réelle à un prestataire de paiement (PSP) ou à un opérateur Mobile Money.

## Acteurs et rôles

| Rôle système | Responsabilités prévues |
| --- | --- |
| **BUYER — Acheteur** | Créer et financer un escrow, confirmer la réception, annuler avant financement ou ouvrir un litige. |
| **SELLER — Vendeur** | Consulter ses transactions, signaler la livraison avec une preuve ou un code, et ouvrir un litige. |
| **ADMIN — Médiateur** | Consulter les transactions et les journaux d'audit, examiner les litiges et décider de `RELEASE` ou `REFUND`. |

## Cycle de vie d'une transaction

États et transitions spécifiés pour le MVP, mais pas encore implémentés dans le dépôt :

```mermaid
stateDiagram-v2
    [*] --> CREATED: CREATE — acheteur
    CREATED --> CANCELLED: CANCEL — acheteur, avant financement
    CREATED --> FUNDED: FUND — financement confirmé
    FUNDED --> DELIVERED: DELIVER — vendeur, preuve requise
    DELIVERED --> RELEASED: RELEASE — réception confirmée par l'acheteur
    FUNDED --> DISPUTED: DISPUTE — acheteur ou vendeur
    DELIVERED --> DISPUTED: DISPUTE — acheteur ou vendeur
    DISPUTED --> RELEASED: RESOLVE_RELEASE — admin
    DISPUTED --> REFUNDED: RESOLVE_REFUND — admin
    CANCELLED --> [*]
    RELEASED --> [*]
    REFUNDED --> [*]
```

Les transitions non prévues doivent être rejetées. Un litige exige un motif et bloque toute libération automatique jusqu'à la décision d'un administrateur.

## Règles métier et exigences du MVP

Les règles ci-dessous sont des exigences de conception, pas des garanties déjà fournies par le code actuel.

- **Parties distinctes :** un utilisateur ne peut pas être à la fois acheteur et vendeur d'une même transaction.
- **Montants exacts :** stocker les montants en entiers dans l'unité monétaire mineure (par exemple, centimes), jamais en nombres flottants.
- **Idempotence :** exiger une `Idempotency-Key` pour les mutations d'état financier ; une répétition avec la même clé et la même charge utile doit renvoyer le résultat initial sans retraitement.
- **Atomicité :** enregistrer le changement d'état et l'entrée du journal d'audit dans une transaction SQL unique.
- **Concurrence :** empêcher les mises à jour concurrentes incompatibles par verrouillage ou contrôle de version.

## Stack technique

**Stack cible du MVP :**

- Python 3.12+ et FastAPI ;
- PostgreSQL 16 ;
- Docker et Docker Compose.

Les tests automatisés avec `pytest` et `httpx` sont prévus dans le cahier des charges, mais ne sont pas encore configurés dans le dépôt. À ce jour, les fichiers de dépendances présents sont vides ; aucune de ces technologies n'est donc déclarée comme installée ou opérationnelle.

## Architecture du dépôt

Le dépôt contient actuellement cette ébauche de structure ; les fichiers applicatifs listés sont vides :

```text
app/
├── core/
│   ├── config.py
│   └── security.py
├── db/
│   └── session.py
├── models/
│   └── users.py
├── routers/
│   └── users.py
└── main.py
```

Cette arborescence est un point de départ. Le modèle de transaction, les litiges, les journaux d'audit, les migrations et les tests restent à créer.

## Démarrage local

Le dépôt ne contient pas encore de `Dockerfile`, de fichier Docker Compose, de dépendances renseignées ni d'application initialisée. Il n'existe donc pas de commande vérifiable pour démarrer le service localement. Les instructions de lancement seront ajoutées avec la configuration exécutable.

## Configuration

Aucune variable d'environnement n'est actuellement référencée dans le code ou la configuration. Le fichier `.env` du dépôt est vide ; aucun nom ni valeur de variable n'est spécifié à ce stade. Les secrets ne devront pas être ajoutés au code source lorsque la configuration sera implémentée.

## Documentation de l'API

L'application FastAPI n'est pas encore initialisée dans `app/main.py` : la documentation interactive n'est donc pas disponible actuellement. Lorsque l'application sera lancée avec la documentation par défaut activée, FastAPI expose habituellement Swagger UI sur `/docs` et le schéma OpenAPI sur `/openapi.json`.

## Sécurité, audit et fiabilité

Le cahier des charges prévoit une authentification par jeton à durée limitée, un contrôle des rôles et de l'appartenance à la transaction, une validation stricte des entrées, ainsi qu'un journal d'audit en ajout seul. Il demande également la protection des mutations contre les répétitions et les accès concurrents.

Ces mécanismes ne sont pas encore vérifiables dans le dépôt. Le projet ne doit pas être utilisé pour gérer des fonds réels en l'état. L'intégration PSP, l'interface web/mobile et la gestion dynamique de plusieurs devises sont hors périmètre du MVP.

## État du projet

**Phase de démarrage — squelette non fonctionnel.** La structure Python a été amorcée, mais les dépendances, les modèles métier, les routes, les tests et la configuration Docker restent à réaliser. Le périmètre décrit ici constitue le référentiel fonctionnel visé pour le MVP.

## Contribuer

Les contributions sont les bienvenues, notamment sur le modèle de données, les transitions d'état, la sécurité et la configuration locale.

1. Ouvrez une issue pour discuter d'un changement important.
2. Travaillez sur une branche dédiée avec des changements ciblés.
3. Dans votre pull request, expliquez le comportement ajouté et les vérifications effectuées.

Aucune suite de tests ni convention de contribution n'étant configurée pour le moment, décrivez clairement les vérifications manuelles réalisées.

## Licence

Aucune licence n'est déclarée dans le dépôt pour le moment.
