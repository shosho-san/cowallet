# Contrôles sur les pull requests

Le contrôle Cowallet CI valide le résultat du workflow de sécurité. Les modifications limitées au README, aux conditions d’utilisation ou aux fichiers Markdown et PNG dans `docs/` exécutent Gitleaks. Les autres modifications exécutent aussi les tests backend, CodeQL et les contrôles d’image.
