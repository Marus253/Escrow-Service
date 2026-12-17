# Escrow API

> API REST de démonstration pour encadrer des paiements entre acheteurs et vendeurs avec des fonds fictifs.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)

## État du projet

Le dépôt contient une API FastAPI fonctionnelle pour un MVP de démonstration : inscription et authentification, soldes fictifs, création et suivi d'un séquestre, livraison, libération ou remboursement, litiges et journal d'audit. Les migrations Alembic, la configuration Docker Compose et les tests automatisés sont également présents.

**Aucun fonds réel n'est déplacé.** Les crédits de solde sont simulés ; aucun prestataire de paiement (PSP) ni opérateur Mobile Money n'est intégré. Ce projet ne doit pas servir à gérer de l'argent réel ni être déployé en production sans revue et durcissement adaptés.

## Fonctionnement

```mermaid
sequenceDiagram
    actor Buyer as Acheteur
    participant API as Escrow API
    actor Seller as Vendeur
    actor Admin as Administrateur

    Buyer->>API: Crée un séquestre et le finance
    Note over API: Le montant fictif est déplacé vers le solde bloqué
    Seller->>API: Signale la livraison avec preuve
    alt Réception confirmée
        Buyer->>API: Confirme la réception
        API-->>Seller: Crédit du solde fictif
    else Litige ouvert par une partie
        Buyer->>API: Ouvre un litige
        Admin->>API: Motive une décision RELEASE ou REFUND
        API-->>Buyer: Remboursement ou crédit du vendeur
    end
```

Les montants sont des entiers en unité monétaire mineure (`amount_minor`). Les devises prises en charge sont `USD` et `CDF`.

## Rôles et cycle de vie

- **BUYER** : crée et finance un séquestre, confirme la réception, l'annule avant financement ou ouvre un litige.
- **SELLER** : consulte ses transactions, signale la livraison et peut ouvrir un litige.
- **ADMIN** : consulte les transactions et leurs journaux, puis tranche les litiges par `RELEASE` ou `REFUND`. L'inscription publique ne permet pas de créer un compte administrateur.

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> CANCELLED: annulation par l'acheteur
    CREATED --> FUNDED: financement fictif
    FUNDED --> DELIVERED: livraison par le vendeur
    DELIVERED --> RELEASED: réception confirmée par l'acheteur
    FUNDED --> DISPUTED: litige par acheteur ou vendeur
    DELIVERED --> DISPUTED: litige par acheteur ou vendeur
    DISPUTED --> RELEASED: décision admin RELEASE
    DISPUTED --> REFUNDED: décision admin REFUND
```

Les transitions non prévues sont rejetées. Un litige bloque le règlement jusqu'à la décision d'un administrateur. Les mutations requièrent une clé `Idempotency-Key` : la même clé et la même requête rejouent la réponse initiale ; réutiliser la clé avec une autre requête renvoie une erreur `409`.

## API

La documentation interactive est disponible sur `/docs` et le schéma OpenAPI sur `/openapi.json` lorsque le service tourne. À l'exception de l'inscription, de la connexion et de `/health`, les routes nécessitent un jeton Bearer obtenu via `/auth/token`.

| Méthode | Route | Description |
| --- | --- | --- |
| `GET` | `/health` | Vérifie l'API et la connexion à la base de données. |
| `POST` | `/auth/register` | Inscrit un acheteur ou un vendeur et crée ses soldes USD/CDF. |
| `POST` | `/auth/token` | Authentifie l'utilisateur et retourne un jeton d'accès. |
| `GET` | `/users/me` | Retourne le profil de l'utilisateur connecté. |
| `GET` | `/balances` | Consulte ses soldes disponibles et bloqués. |
| `POST` | `/balances/demo-credit` | Ajoute un crédit fictif (désactivé en environnement `production`). |
| `POST` | `/transactions` | Crée un séquestre. |
| `GET` | `/transactions` | Liste les séquestres accessibles, avec pagination `limit`/`offset`. |
| `GET` | `/transactions/{id}` | Consulte un séquestre accessible. |
| `GET` | `/transactions/{id}/logs` | Consulte son journal d'audit. |
| `POST` | `/transactions/{id}/fund` | Bloque le montant sur le solde de l'acheteur. |
| `POST` | `/transactions/{id}/deliver` | Enregistre la livraison et sa référence/preuve. |
| `POST` | `/transactions/{id}/release` | Libère les fonds au vendeur après livraison. |
| `POST` | `/transactions/{id}/dispute` | Ouvre un litige avec un motif. |
| `POST` | `/transactions/{id}/resolve` | Permet à un administrateur de décider `RELEASE` ou `REFUND`, avec motif. |
| `POST` | `/transactions/{id}/cancel` | Annule un séquestre avant son financement. |

Toutes les mutations d'état, y compris le crédit fictif, exigent l'en-tête `Idempotency-Key`. Les routes contrôlent le rôle et l'accès aux transactions ; les montants sont validés comme entiers strictement positifs.

## Démarrage avec Docker Compose

Prérequis : Docker avec le plugin Compose.

```bash
cp .env.example .env
```

Pour un usage local, les valeurs fournies dans `.env.example` sont des valeurs de développement. Remplacez-les par vos propres valeurs et ne réutilisez jamais ces identifiants en dehors d'un environnement local.

```bash
docker compose up --build
```

Compose démarre PostgreSQL 16 et l'API ; le conteneur applique les migrations Alembic avant de lancer Uvicorn. L'API est alors accessible sur `http://localhost:8000` et sa documentation sur `http://localhost:8000/docs`.

## Tests

Avec [uv](https://docs.astral.sh/uv/) installé, les tests de parcours API et de contrôles de sécurité s'exécutent par défaut sur une base SQLite isolée :

```bash
uv sync --group dev
uv run pytest -q
```

La suite comprend aussi un test de concurrence qui nécessite PostgreSQL. Pour lancer la suite dans l'environnement PostgreSQL de test défini par Compose :

```bash
docker compose --profile test up --build --abort-on-container-exit --exit-code-from integration-tests
```

## Configuration

L'application lit les variables d'environnement (ou le fichier `.env`) suivantes :

| Variable | Rôle |
| --- | --- |
| `ENVIRONMENT` | `development`, `test` ou `production` (défaut : `development`). |
| `DATABASE_URL` | URL SQLAlchemy ; SQLite est utilisé par défaut pour le développement local, PostgreSQL est configuré par Compose. |
| `JWT_SECRET_KEY` | Clé secrète requise au démarrage, d'au moins 32 caractères. Utilisez une valeur aléatoire privée. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Durée de validité du jeton (défaut : 30 minutes). |
| `POSTGRES_DB` | Nom de la base PostgreSQL Compose (défaut : `escrow_db`). |
| `POSTGRES_USER` | Utilisateur PostgreSQL Compose (défaut : `escrow`). |
| `POSTGRES_PASSWORD` | Mot de passe PostgreSQL Compose ; doit être défini dans `.env`. |
| `POSTGRES_PORT` | Port hôte PostgreSQL Compose (défaut : `5432`). |

En production, l'application refuse SQLite et les crédits fictifs sont désactivés. Cette restriction ne constitue pas à elle seule une garantie de préparation à la production.

## Stack et architecture

- Python 3.12+, FastAPI, Pydantic et SQLAlchemy 2.
- PostgreSQL 16 pour Compose ; SQLite pour les tests locaux.
- Alembic pour les migrations ; pytest et httpx pour les tests.
- Docker multi-stage pour l'exécution de l'API et les tests.

```text
app/
├── core/       # Configuration, base de données, auth, dépendances, idempotence
├── models/     # Utilisateurs, soldes, transactions, audit et idempotence
├── routers/    # Auth, utilisateurs, soldes et transactions
├── schemas/    # Validation des entrées et sorties API
└── main.py
migrations/     # Configuration et versions Alembic
tests/          # Fixtures, parcours de séquestre et contrôles de sécurité
```

Les mises à jour de transaction, les écritures d'audit et les enregistrements d'idempotence sont effectués dans la même transaction de base de données. Le verrouillage des lignes protège notamment les changements de solde concurrents sur PostgreSQL. Les mots de passe sont hachés et les jetons d'accès sont signés avec HS256.

## Limites

Ce MVP ne comprend pas d'intégration PSP/Mobile Money, d'interface web ou mobile, ni de prise en charge dynamique d'autres devises. Les fonds et les crédits sont fictifs. L'attribution du rôle `ADMIN` nécessite une opération d'administration en base de données et n'est pas exposée par l'inscription publique.

## Contribuer

Les contributions sont les bienvenues. Pour un changement important, ouvrez d'abord une issue, puis soumettez une pull request décrivant le comportement modifié et les tests exécutés.

## Licence

Aucune licence n'est déclarée dans le dépôt pour le moment.
