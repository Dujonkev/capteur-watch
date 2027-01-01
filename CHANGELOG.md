# Journal des versions

## 1.2.0

- **Carte de tableau de bord intégrée** (`custom:capteur-watch-card`) : chargée automatiquement, elle liste les capteurs muets, sans état et à pile faible, en thème clair ou sombre.
- **Blueprint** : version minimale de Home Assistant déclarée (`min_version`).

## 1.1.3

Une suggestion de bastgau, sur le forum HACF.

- **Capteurs surveillés** : l'entité `sensor.capteur_watch_watched_sensors` expose désormais la liste triée des entités surveillées dans l'attribut `entities`, exclu automatiquement du recorder (`_unrecorded_attributes`) pour ne pas alourdir la base de données.

## 1.1.2

Deux retours de bastgau, sur le forum HACF.

- **Vérifier maintenant** : juste après un redémarrage, le bouton explique qu'il faut attendre et combien de minutes, au lieu de ne rien faire.
- **Réglages** : changer un réglage, comme les appareils à ignorer, ne relance plus l'attente. La vérification se fait tout de suite.

## 1.1.1

- **Home Assistant 2027** : la liste des appareils n'est plus lue d'une façon que Home Assistant retire en 2027.9.

## 1.1.0

- **Étiquettes à ignorer** : les appareils qui portent une étiquette choisie (par exemple « no-watch ») ne sont plus vérifiés. À régler dans **Configurer**. Une idée de bastgau, sur le forum HACF.

## 1.0.0

Première version : capteurs muets, capteurs sans état, piles faibles, événements et blueprint d’alerte.
