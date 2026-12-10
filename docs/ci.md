# Contrôles sur les pull requests

Le contrôle Cowallet CI valide le résultat du workflow de sécurité. Les modifications limitées au README, aux conditions d’utilisation ou aux fichiers Markdown et PNG dans `docs/` exécutent Gitleaks. Les autres modifications exécutent aussi les tests backend, CodeQL et les contrôles d’image.

## Validation expérimentale

Le 10 décembre 2026, la PR #74 a permis de vérifier le comportement de la CI pour une modification exclusivement documentaire, avant la fusion de la PR #73.

| Job | Résultat |
| --- | --- |
| `secrets` (Gitleaks) | Réussi |
| `Cowallet CI` | Réussi |
| `backend` | Ignoré |
| `image` | Ignoré |
| `codeql` | Ignoré |
| `publish` | Ignoré |

Le contrôle Cowallet CI a réussi 18 secondes après le lancement du workflow.
[Exécution GitHub Actions de référence](https://github.com/shosho-san/cowallet/actions/runs/48595007216).
