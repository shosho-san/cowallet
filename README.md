# Le Panier de Sous

<p align="center">
  <img src="docs/logo.png" alt="Logo du Panier de Sous" width="120" />
</p>

Le Panier de Sous est une application de budget auto-hébergée pour deux personnes. Chaque membre peut voir combien il lui reste à verser sur le compte commun, qui a avancé un achat et quels remboursements restent à recevoir. La connexion bancaire est facultative. L’interface est disponible en français et en anglais, sur ordinateur ou comme application installée sur téléphone.

## Se repérer dans le mois

Après connexion, **Accueil** ouvre le mois courant sur les comptes de la personne connectée. Le sélecteur permet de consulter l’autre membre, le compte commun, les opérations à attribuer ou tout le foyer. Les flèches changent de mois. Toucher le nom du mois ouvre la liste pour en choisir, créer ou supprimer un. Les anciens favoris vers `/months` ouvrent l’accueil.

| Écran | Ce qu’on y fait |
| --- | --- |
| **Accueil** | Déplier les dépenses nettes, consulter les remboursements en attente et ouvrir leur dossier, y compris pour une avance d’un mois précédent. **Voir les dépenses prévues** ouvre le prévisionnel du foyer. |
| **Opérations** | Filtrer les écritures du mois, ouvrir leur fiche et comparer les dépenses nettes des deux membres par catégorie. Les montants communs et ceux sans titulaire apparaissent séparément. |
| **À deux** | Indiquer pour qui un achat a été payé, ajuster sa répartition et enregistrer les règlements entre membres. Le solde tient compte des mois précédents. |
| **Budget perso** | Estimer son disponible à partir de ses revenus, de sa part du foyer, de ses dépenses personnelles et de ses investissements. Chaque montant ouvre son détail. Ce budget est privé. |

La **recherche** parcourt tous les mois. On peut retrouver une opération par son commerçant, son libellé ou une note, affiner par type, catégorie ou montant, puis ouvrir directement la fiche. L’**historique** permet de comparer le prévu et le réalisé par mois, de détailler une catégorie par commerçant et d’exporter les données au format CSV.

<details>
<summary>Aperçu de l’historique et du détail par catégorie</summary>

<p>
  <img src="docs/cowallet-history.png" alt="Évolution du budget dans l’historique" width="38%" />
  <img src="docs/cowallet-categories.png" alt="Détail des dépenses par catégorie" width="38%" />
</p>
</details>

## Préparer le compte commun

1. Dans **Dépenses prévues**, saisir les charges du mois et la répartition du foyer. Une dépense peut se répéter chaque mois ou être échelonnée. La contribution attendue de chaque membre reste ajustable au centime pour le mois.
2. À réception d’un virement sur le compte commun, vérifier le membre auquel le crédit est attribué. Si nécessaire, le choisir dans la fiche. Le prévisionnel indique la cible, les versements reçus et le reste à verser, même en cas de versement partiel.
3. Associer une dépense prévue au débit réellement payé. Pour les échéances suivantes, l’application peut reconnaître le même mandat ou le même commerçant au même montant sur le même compte. Si plusieurs paiements conviennent, le choix reste manuel.

La fiche du nouveau mois est préparée le 1er à **6 h 55, heure de Paris**, même si la synchronisation bancaire est désactivée. Les charges récurrentes et les échéances en cours sont reprises. On peut préparer le mois en avance et conserver ses réglages. Le traitement du matin rattrape une création manquée. Lorsqu’une catégorie a dépassé son budget au moins deux mois sur les trois précédents, sa dépense moyenne aide à fixer le prochain montant.

Le calculateur du **Budget perso** accepte les dépenses hebdomadaires, mensuelles, trimestrielles, annuelles, ponctuelles ou en quatre fois. Le disponible et le diagramme des flux tiennent compte du rythme choisi pour le mois consulté.

## Suivre un remboursement

| Situation | Dans l’application |
| --- | --- |
| Un membre paie les courses du foyer avec son compte personnel | Dans la fiche de l’achat, choisir **Commun**. Pour 60 € partagés à 50/50, l’autre membre doit 30 €. La répartition peut être ajustée pour cet achat. |
| Un membre avance 60 € pour l’autre | Choisir le nom du bénéficiaire. Les 60 € lui sont imputés. **À deux** tient compte des créances réciproques et des règlements déjà enregistrés. Un achat payé depuis le compte commun ne crée aucune dette entre membres. |
| Une entreprise doit rembourser une avance | Marquer le débit **À rembourser**. Il apparaît dans **Opérations → Hors budget**. Associer chaque crédit reçu à l’avance. Pour 100 € avancés et 40 € reçus, la fiche indique encore 60 € à récupérer. Le débit et les crédits associés sont exclus des dépenses courantes. |

Depuis **Accueil → Remboursements en attente**, ouvrir le dossier d’une avance pour retrouver l’opération d’origine, l’entreprise, le contact, la référence et l’historique. Une date de prochaine relance alimente **Relances à faire**. Après avoir contacté l’entreprise, choisir **Consigner une relance** pour enregistrer la date, le moyen de contact, la réponse et la prochaine échéance éventuelle.

## Importer et rapprocher les opérations

Dans **Paramètres → Banques et comptes**, connecter les établissements disponibles via Enable Banking, renommer les connexions et attribuer un profil à chaque compte (un membre ou **Commun**). Deux comptes ou portefeuilles du même établissement peuvent ainsi être distingués. Les débits et crédits comptabilisés des comptes activés sont importés à **7 h, heure de Paris**, avec une nouvelle tentative à midi en cas d’échec. L’import manuel par mois permet aussi de sélectionner les écritures, avec détection des doublons.

| Écritures à rapprocher | Fonctionnement |
| --- | --- |
| Achat PayPal et prélèvement bancaire | Associer le portefeuille PayPal au compte effectivement débité. La règle traite les écritures déjà importées et les imports suivants. Pour un trajet Uber réglé par PayPal, l’achat rapproché affiche Uber. Un libellé saisi manuellement reste prioritaire. |
| Virement entre deux comptes du foyer | Relier les deux comptes dans les paramètres. Un débit et un crédit compatibles sont rapprochés pour suivre le transfert sans le compter comme dépense. Les correspondances ambiguës restent à vérifier dans la fiche. |
| Achat PayPal en quatre fois | Depuis la fiche de l’achat ou d’une échéance, confirmer leur association. La fiche présente le prix marchand, les échéances et les débits associés. Une échéance confirmée ne compte pas une seconde fois dans la catégorie de l’achat. |

La fiche conserve le libellé bancaire d’origine et les détails transmis par l’établissement. Chaque membre peut modifier le libellé d’une opération et, pour un commerçant reconnu, appliquer ce nom à ses achats passés et futurs. Une note peut être propre à l’opération ou suivre un mandat SEPA. Les catégories et moyens de paiement sont personnalisables. La catégorisation peut reprendre les choix précédents pour un commerçant reconnu.

## Installer avec Docker

Depuis une copie du dépôt, partir du [fichier Compose fourni](docker-compose.example.yml).

```bash
cp docker-compose.example.yml docker-compose.yml
```

Dans la copie, remplacer `<host_folder_data>` par le dossier persistant destiné à `/data`. Régler `PUID` et `PGID` sur les identifiants numériques du compte de service et lui donner les droits de lecture et d’écriture sur le dossier et les fichiers SQLite existants. Pour créer les catégories et moyens de paiement initiaux en français, choisir `APP_LANG=fr` avant la première configuration.

```bash
docker compose up -d
```

L’image est `ghcr.io/shosho-san/cowallet:latest`. Le fichier Compose expose le service sur `127.0.0.1:8000`. Sur l’hôte, ouvrir `http://localhost:8000`. Pour un accès distant, configurer le reverse proxy HTTPS et les paramètres WebAuthn pour l’adresse publique choisie. [Guide de déploiement et de sécurité](docs/security-hardening.md).

### Créer les deux comptes

Sur l’hôte Docker, générer les codes d’inscription en utilisant les mêmes UID et GID que dans Compose. Exemple pour `1000:1000` :

```bash
docker compose exec --user 1000:1000 cowallet python -m app.registration
```

Chaque personne utilise son code pour s’inscrire. L’assistant `/setup` permet aussi de créer les deux comptes en une fois. Le lien d’invitation sert à rejoindre le foyer et la création d’un compte demande son code d’inscription. Relancer la commande remplace les codes inutilisés. La deuxième inscription ferme les inscriptions. Les comptes existants comptent dans la limite de deux et supprimer un compte ne libère pas de place.

### Tester le compte du partenaire

Sur une instance de test, ajouter `ALLOW_ACCOUNT_TESTING=1` dans l’environnement du service `cowallet` et appliquer la configuration avec `docker compose up -d`. Dans **Réglages → Profil**, chaque membre connecté peut alors ouvrir le compte de l’autre en un clic. Le bandeau indique le compte actif dans cet onglet et permet de revenir au sien. Les modifications portent sur les données réelles du compte testé. Retirer la variable et réappliquer Compose désactive la bascule.

### Activer la connexion bancaire

1. Générer la paire de clés. Conserver la clé privée sur l’hôte et transmettre uniquement la clé publique à Enable Banking.

   ```bash
   openssl genpkey -algorithm RSA -out enablebanking.pem -pkeyopt rsa_keygen_bits:4096
   openssl rsa -in enablebanking.pem -pubout -out enablebanking_pub.pem
   ```

2. Créer une application dans la console [Enable Banking](https://enablebanking.com), y déposer `enablebanking_pub.pem` et relever l’App ID. Enregistrer l’URL publique exacte de retour, par exemple `https://budget.example.org/bank/callback`.
3. Déposer la clé privée dans un dossier de secrets lisible par le compte de service. Compléter les listes `environment` et `volumes` **existantes** du service `cowallet` avec les entrées suivantes, en conservant le montage `/data`.

   ```yaml
   environment:
     - ENABLEBANKING_APP_ID=<app-id>
     - ENABLEBANKING_PRIVATE_KEY_PATH=/backend/secrets/enablebanking.pem
   volumes:
     - <dossier_secrets>/enablebanking.pem:/backend/secrets/enablebanking.pem:ro
   ```

4. Appliquer les changements avec `docker compose up -d`, puis ouvrir **Paramètres → Banques et comptes** pour autoriser l’accès auprès de la banque et choisir les comptes. Un rappel prévient de l’expiration prochaine du consentement.

### Configurer l’instance

| Variable | Effet |
| --- | --- |
| `PUID`, `PGID` | Identifiants du processus dans le conteneur. Valeur par défaut pour chacun : `1000`. |
| `APP_LANG` | Langue des données initiales, `en` par défaut ou `fr`. La langue de l’interface se choisit séparément dans l’application. |
| `SECRET_KEY` | Clé de signature des jetons. Générée et conservée au premier démarrage si elle est omise. |
| `ALLOW_REGISTRATION`, `MAX_GROUPS` | `ALLOW_REGISTRATION=0` ferme les inscriptions avant la deuxième place. `MAX_GROUPS` limite le nombre de foyers (un par défaut). |
| `AUTO_IMPORT` | `0` désactive l’import bancaire planifié. La création mensuelle reste active. |
| `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`, `WEBAUTHN_RP_NAME` | Pour les passkeys, adapter les valeurs de Compose à son domaine. Pour `https://budget.example.org:8443`, utiliser `budget.example.org` comme RP ID et l’URL HTTPS complète avec le port comme origine. Le nom affiché peut rester `Le Panier de Sous`. |

Chaque membre peut ajouter une passkey dans les paramètres de son compte. Après enregistrement, les nouvelles connexions à ce compte demandent le mot de passe puis la passkey. Enregistrer une deuxième clé sur un autre appareil permet de conserver un accès de secours.

### Mettre à jour

Sauvegarder la base SQLite avant la mise à jour, soit conteneur arrêté, soit avec l’API de sauvegarde SQLite. Depuis le répertoire du projet Compose :

```bash
docker compose pull
docker compose up -d
```

## Application mobile et notifications

Ajouter l’application à l’écran d’accueil depuis Safari sur iOS ou un navigateur compatible sur Android. Dans **Paramètres → Notifications**, activer l’appareil, puis choisir les alertes souhaitées : modifications du partenaire, import bancaire et expiration d’accès, premier dépassement de budget du mois ou rappel du 28 si le mois suivant reste à préparer.

<a id="privacy"></a>

## Confidentialité

Les données du foyer sont conservées sur l’instance dans le volume `/data`. L’application ne collecte pas de télémétrie. La synchronisation bancaire échange avec Enable Banking lorsqu’elle est activée. Le sélecteur de banques peut charger les logos des établissements. Les notifications activées transitent par le service push du navigateur. [Conditions d’utilisation](CONDITIONS.md).

## Projet et licence

Le Panier de Sous est un fork de CoWallet. Le frontend utilise React, Vite et Tailwind CSS, avec Recharts pour les graphiques. FastAPI sert l’API et le frontend compilé depuis le même conteneur. Les données sont stockées dans SQLite via SQLAlchemy.

Le projet CoWallet d’origine accueille les [signalements](https://github.com/ninidas/cowallet/issues) et les [discussions](https://github.com/ninidas/cowallet/discussions). Le code est distribué sous [licence AGPL-3.0](LICENSE). Pour distribuer une version modifiée, choisir un nom et un logo distincts. La licence du code ne couvre pas le nom ni le logo CoWallet.
