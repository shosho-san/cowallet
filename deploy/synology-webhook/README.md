# Alerte de mise à jour Cowallet sur Synology

Après une publication réussie sur `main`, GitHub envoie un webhook au NAS. Le récepteur valide la signature et dépose une demande persistante. Le noyau Linux réveille le vérificateur local, qui télécharge `ghcr.io/shosho-san/cowallet:latest` et compare son identifiant à celui du conteneur en cours nommé `cowallet`. Une différence déclenche un e-mail. La mise en production se fait ensuite manuellement.

## Installer le récepteur

Prérequis : DSM 7 avec Container Manager, Python 3 sur l’hôte et un expéditeur SMTP DSM fonctionnel avec `ssmtp`. Pour Gmail, Synology décrit la configuration SMTP nécessaire aux scripts dans [sa documentation](https://kb.synology.com/DSM/tutorial/How_to_use_Gmail_SMTP_server_to_send_emails_for_DSM).

Télécharger cette révision via **Code → Download ZIP** sur GitHub et décompresser l’archive dans un dossier privé du NAS, ou utiliser un clone Git. Depuis la racine de cette copie du dépôt sur le NAS, utiliser un terminal administrateur (`sudo -i`, puis revenir à la racine du dépôt). Le dossier choisi pour ce **nouveau projet** et son parent doivent être réservés aux administrateurs en écriture. Si le dossier existe déjà, vérifier son contenu avant d’y installer les fichiers.

```sh
hook=/volume1/docker/cowallet-webhook
install -d -m 0755 "$hook"
install -m 0644 deploy/synology-webhook/receiver.py deploy/synology-webhook/compose.yaml "$hook/"
install -d -m 0700 /usr/local/etc/cowallet-webhook
install -m 0700 deploy/synology-webhook/checker.py /usr/local/etc/cowallet-webhook/
install -d -o 65532 -g 65532 -m 0700 "$hook/queue"
cd "$hook"
(umask 077; set -C; openssl rand -hex 32 > github.secret) &&
  chown 65532:65532 github.secret && chmod 0400 github.secret
docker compose up -d
```

La commande de génération refuse d’écraser un secret existant. Conserver cette valeur sur le NAS et dans le champ **Secret** du webhook GitHub. Le service écoute sur `127.0.0.1:18087`. Il ne monte que son code, le secret et le dossier de demandes.

## Démarrer le vérificateur sur DSM

1. Vérifier `command -v python3`, `command -v docker` et `command -v ssmtp` sur le NAS. Tester la livraison de bout en bout avec le destinataire réel, par exemple `printf 'Subject: Test Cowallet\n\nTest depuis le NAS.\n' | ssmtp adresse@example.org`.
2. Créer une tâche DSM dans **Panneau de configuration → Planificateur de tâches → Créer → Tâche déclenchée → Script défini par l’utilisateur**, compte `root`, événement **Démarrage**. Utiliser le chemin de Python 3 trouvé à l’étape précédente et remplacer le destinataire dans la commande ci-dessous.
3. Activer la tâche et cliquer sur **Exécuter** pour le premier démarrage. Elle attend les événements du dossier local. Un verrou empêche de lancer deux vérificateurs.

```sh
exec /usr/bin/python3 /usr/local/etc/cowallet-webhook/checker.py \
  --queue /volume1/docker/cowallet-webhook/queue \
  --state /usr/local/etc/cowallet-webhook/state \
  --email adresse@example.org
```

Les erreurs temporaires Docker et SMTP laissent la demande en attente. L’intervalle entre les tentatives augmente jusqu’à cinq minutes. Le vérificateur mémorise l’image après acceptation de l’e-mail par le relais SMTP. Le journal de la tâche indique les erreurs et le résultat du contrôle.

## Relier le webhook

- **DNS et DSM** — Choisir un nom dédié avec un certificat valide. Dans **Portail de connexion → Avancé → Proxy inversé**, créer une source HTTPS sur ce nom et un port DSM libre dédié (exemple `54443`), destination HTTP `127.0.0.1:18087`.
- **UniFi et pare-feu DSM** — Rediriger un port WAN dédié vers le port DSM dédié. Limiter cette entrée aux plages pour webhooks, champ `hooks` de [l’API Meta GitHub](https://api.github.com/meta). Autoriser ces sources avant le refus de toutes les autres sur cette entrée. Conserver les règles de l’entrée de l’application. Revoir la liste lorsque GitHub la met à jour. Pour IPv6, publier une adresse AAAA seulement si le filtrage IPv6 est également configuré.
- **GitHub** — Dans le dépôt **Settings → Webhooks → Add webhook**, saisir `https://<nom-dédié>:<port-WAN>/github`, choisir `application/json`, recopier le contenu de `github.secret`, laisser la vérification TLS activée et sélectionner uniquement **Workflow runs**. Le filtre accepte `.github/workflows/security-checks.yml`, branche `main`, exécution `push` ou `workflow_dispatch` réussie. La fin de ce workflow suit la vérification du tag publié sur GHCR.

## Vérifier et exploiter

1. Dans GitHub, ouvrir **Recent deliveries**. Le **ping** initial doit obtenir **204**. Il teste la connexion, TLS et le secret.
2. Après la prochaine publication sur `main`, la livraison `workflow_run.completed` réussie doit obtenir **202**. Les autres événements signés reçoivent **204**. Le **202** confirme la prise en charge locale. Consulter ensuite le journal du vérificateur DSM et, si une version attend, la boîte mail.
3. Pour tester la partie NAS avant une publication, exécuter `mkdir /volume1/docker/cowallet-webhook/queue/pending` depuis une session administrateur. Si le conteneur est à jour, le journal le confirme. Si une demande est déjà en attente, elle sera traitée par le même vérificateur.
4. Si le NAS était hors ligne pendant la livraison, utiliser **Redeliver** dans GitHub après son retour. Une livraison répétée relance la comparaison avec le tag actuel. Une version déjà signalée ne génère pas un deuxième e-mail en fonctionnement normal. Une interruption entre l’acceptation SMTP et l’écriture de l’état peut exceptionnellement renvoyer le message.
