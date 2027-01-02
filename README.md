<p align="center"><img src="custom_components/capteur_watch/brand/logo@2x.png" alt="Capteur Watch" width="360"></p>

<h1 align="center">🔇 Capteur Watch pour Home Assistant</h1>

<p align="center"><b>Repère les capteurs qui ne parlent plus, même quand ils affichent encore une valeur.</b></p>

<p align="center">
  <a href="https://github.com/Dujonkev/capteur-watch/releases"><img src="https://img.shields.io/github/v/release/Dujonkev/capteur-watch?label=version&color=0b5fa5" alt="Dernière version"></a>
  <a href="https://github.com/Dujonkev/capteur-watch/actions/workflows/validate.yaml"><img src="https://github.com/Dujonkev/capteur-watch/actions/workflows/validate.yaml/badge.svg" alt="Validation"></a>
  <a href="https://forum.hacf.fr/t/86968"><img src="https://img.shields.io/badge/forum-HACF-18BCF2" alt="Sujet sur le forum HACF"></a>
  <a href="https://buymeacoffee.com/mrdjango"><img src="https://img.shields.io/badge/M'offrir%20un%20caf%C3%A9-FF813F?logo=buymeacoffee&logoColor=white" alt="M'offrir un café"></a>
</p>

<p align="center"><i>English summary at the <a href="#-english">end of this page</a>.</i></p>

Un détecteur de fuite dont la pile est morte peut rester sur « Sec » pendant des mois. Il n'est pas « indisponible », donc rien ne te prévient. Capteur Watch regarde **la dernière fois que chaque capteur a vraiment donné de ses nouvelles**.

## 🚀 Installation

1. **Paramètres → Marketplace → Ajouter grâce à un lien** → colle `https://github.com/Dujonkev/capteur-watch` → **Ajouter**.
2. Installe **Capteur Watch**, puis redémarre Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → Capteur Watch**.

Il n'y a rien à lister : les capteurs sont trouvés tout seuls. Prérequis : Home Assistant **2025.2** ou plus récent. Installation manuelle possible : copie `custom_components/capteur_watch` dans `/config/custom_components/`.

## 🔎 Ce qui est repéré

| Problème | Signification |
| --- | --- |
| **Muet** | Aucune nouvelle depuis 24 h, toutes entités de l'appareil confondues |
| **Sans état** | Toutes ses mesures sont « inconnu » ou « indisponible » |
| **Pile faible** | 20 % ou moins, ou alerte de pile de l'appareil |

Appareils surveillés : ceux qui mesurent température, humidité, CO₂, pression, luminosité, porte, fenêtre, mouvement, présence, fuite, fumée, gaz ou vibration. Les piles faibles sont signalées pour **tous** les appareils, télécommandes comprises.

## 🧩 Entités

| Entité | Rôle |
| --- | --- |
| `sensor` **Capteurs muets**, **Capteurs sans état**, **Piles faibles** | Nombre d'appareils ; noms dans l'attribut `names`, détails dans `devices` |
| `sensor` **Capteurs surveillés** | Nombre d'appareils vérifiés |
| `binary_sensor` **Problème** | Allumé dès qu'il y a un souci |
| `button` **Vérifier maintenant** | Sinon, vérification toutes les 5 minutes |

## ⚙️ Réglages

| Réglage | Par défaut |
| --- | --- |
| Muet après | 24 h |
| Pile faible sous | 20 % |
| Attente après un redémarrage | 15 min |
| Seulement les capteurs à pile | Oui : évite une alerte pour une TV éteinte |
| Appareils à ignorer | Aucun |
| Étiquettes à ignorer | Aucune : pose l'étiquette sur l'appareil, il est ignoré dès la vérification suivante |

## 🔔 Être prévenu

Importe le blueprint [`alerte_capteur.yaml`](blueprints/automation/capteur_watch/alerte_capteur.yaml) et choisis l'action :

```yaml
action: notify.notify
data:
  title: "{{ titre }}"
  message: "{{ message }}"
```

Pour tes propres automatisations, les événements `capteur_watch_problem` et `capteur_watch_recovered` contiennent `kind` (`silent`, `stateless` ou `low_battery`), `name`, `area`, `last_seen` et `battery`. Les problèmes déjà là à la première vérification après un redémarrage n'envoient pas d'événement.

## 📋 Carte prête à l'emploi

Capteur Watch inclut sa propre carte Lovelace, chargée automatiquement :

```yaml
type: custom:capteur-watch-card
```

Tu peux aussi l'ajouter depuis l'éditeur visuel en cherchant **Capteur Watch** (options facultatives : `title` et `device`).

Si tu préfères une carte Markdown standard :

```yaml
type: markdown
title: Capteurs à vérifier
content: >-
  {% set listes = [('🔇 Muets', 'sensor.capteur_watch_capteurs_muets'),
  ('❓ Sans état', 'sensor.capteur_watch_capteurs_sans_etat'),
  ('🪫 Piles faibles', 'sensor.capteur_watch_piles_faibles')] %}
  {% for titre, entite in listes if state_attr(entite, 'names') %}
  **{{ titre }}** : {{ state_attr(entite, 'names') | join(', ') }}

  {% else %}
  ✅ Tout va bien.
  {% endfor %}
```

## 💡 Bon à savoir

- Juste après l'installation, le compteur part de zéro : un capteur déjà mort est signalé « muet » au bout de 24 h.
- L'historique est gardé après un redémarrage, et une valeur restaurée au démarrage n'est pas prise pour une nouvelle.
- Certains capteurs de porte ne parlent que lorsqu'on ouvre. Si l'un d'eux est signalé à tort, augmente le délai ou ignore-le.

## 🇬🇧 English

Capteur Watch finds sensors that stopped reporting, even when they still show a value. It checks when each device last really reported, survives restarts, and also lists sensors without any state and low batteries. No list to maintain, fully local, configured from the UI, English and French.

## Licence

[MIT](LICENSE)
