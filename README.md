### API de Gestion de Transaction Sécurisées par Séquestre

Dans les commerces à distance et les transactions à distance, le manque de confiance freine les échanges :

- L'acheteur craint de payer sans recevoir le bien ou le service conforme
-Le vendeur craint d'expédier ou de livrer sans garantie d'être payé.

Le but du projet est de concevoir une API RESTfull sécurisée et auditable qui va agir comme un tiers entre l'acheteur et le vendeur. Le systeme bloque temporairement les fonds d'une transactions et ne les libères qu'àprès validation de la livraison ou  résolution d'un éventuel litige.

### ACTEURS 

- Buyer: un utilisateur , qui va crée un escrow, financer la transaction, confirmer la reception/libérer les fonds, annuler avant financement, ouvrir un litige.

-Seller : un autre utilisateur qui  va consulter ses transactions, marquer la commande comme livrée(avec preuve/code), ouvrir un litige.

-Mediateur: C'est l'administrateur il va consulter toutes les transactions et journaux d'audit, trancher un litige (RELEASE ou REFUND).

### SPECIFICATION TECHNIQUE 

-Langage & Framework:Python/FastApi
-BDD: Postgrsql 16
-Conteneurisation: Docker & Docker Compose
