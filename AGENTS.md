## Modifications web

Pour toute modification qui affecte l’expérience web de Cowallet, consulte
les recommandations pertinentes de Chrome Modern Web Guidance :
https://developer.chrome.com/docs/modern-web-guidance

Avant de terminer, vérifie le parcours modifié dans le navigateur.
Selon le changement, contrôle le comportement sur mobile, l’accessibilité
au clavier, la compatibilité des fonctionnalités utilisées et les performances.
Réutilise les tests du projet, notamment Lighthouse lorsque c’est pertinent.

Dans le compte rendu ou la PR, indique ce que tu as vérifié, le résultat
obtenu et les points qui restent à vérifier.

## Mise en production

Quand je demande de mettre une modification en production, suis la PR jusqu’à la réussite des contrôles, fusionne-la, puis vérifie la publication de l’image Docker `latest`. Indique séparément si tu as pu confirmer que le Synology utilise cette image.
