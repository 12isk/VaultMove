# Guide d’utilisation de VaultMove

VaultMove sauvegarde les dossiers de votre choix sur un disque externe et garde les anciennes versions de vos
fichiers. Si vous le voulez, il peut aussi libérer de l’espace sur votre PC en retirant les originaux qui sont en
sécurité sur le disque.

*In English: [User guide](user-guide.md).*

- [1. Installer et configurer](#1-installer-et-configurer)
- [2. Au quotidien](#2-au-quotidien)
- [3. Libérer de l’espace](#3-libérer-de-lespace)
- [4. Dossiers cloud (OneDrive, Dropbox…)](#4-dossiers-cloud-onedrive-dropbox)
- [5. Restaurer des fichiers](#5-restaurer-des-fichiers)
- [6. Mises à jour](#6-mises-à-jour)
- [7. Réglages utiles](#7-réglages-utiles)

## 1. Installer et configurer

1. Téléchargez VaultMove depuis la [dernière version](https://github.com/12isk/VaultMove/releases/latest) :
   - **`VaultMove-Setup-x.y.z.exe`** : l’installeur (conseillé) ;
   - **`VaultMove-Portable-x.y.z.exe`** : un seul exe qui garde ses réglages à côté de lui, par exemple sur une clé
     USB.
2. Windows peut afficher *Windows a protégé votre ordinateur*, car VaultMove n’est pas encore signé. Cliquez sur
   **Informations complémentaires**, puis **Exécuter quand même**. Pour vérifier le fichier avant, comparez son
   SHA-256 avec `SHA256SUMS.txt` sur la page de la version (`Get-FileHash .\VaultMove-Setup-x.y.z.exe` dans
   PowerShell).
3. L’assistant de configuration a trois étapes :
   - **Choisissez votre disque de sauvegarde.** Utilisez un disque USB ou un SSD externe. VaultMove reconnaît le
     disque à son identité, pas à sa lettre : il le retrouve même si Windows lui donne une autre lettre. Un disque
     situé sur le même disque physique que vos fichiers est refusé, sauf si vous l’autorisez (une panne ferait
     perdre les deux copies).
   - **Choisissez quoi sauvegarder.** Ajoutez des dossiers comme Documents et Images. Vous pourrez changer ça plus
     tard.
   - **Libérer de l’espace ?** Laissez désactivé si vous hésitez. Vous pourrez l’activer plus tard (voir la
     partie 3).
4. Cliquez sur **Lancer la sauvegarde**. La première sauvegarde copie tout, elle prend donc du temps. Les suivantes
   ne copient que ce qui a changé.

## 2. Au quotidien

- VaultMove reste dans la **zone de notification** (près de l’horloge). Fermer la fenêtre ne l’arrête pas ;
  utilisez **Quitter VaultMove** dans le menu de l’icône pour l’arrêter.
- Il sauvegarde **toutes les heures** par défaut, et quand vous **branchez le disque de sauvegarde**. Cliquez sur
  **Sauvegarder maintenant** (Ctrl+B) quand vous voulez.
- Si le disque n’a pas été branché depuis 7 jours, une notification vous le rappelle.
- Les sauvegardes se mettent en pause sur batterie sous 30 %, et tournent en priorité basse pour que le PC reste
  réactif.
- **Sauvegarder maintenant** peut aussi copier les fichiers ouverts dans d’autres programmes. Il demande alors
  l’autorisation administrateur (un instantané Windows). Les sauvegardes planifiées ne demandent jamais rien : elles
  passent les fichiers ouverts et réessaient plus tard.
- Pour voir ce que ferait la prochaine sauvegarde sans rien changer, cliquez sur **Aperçu…** (Ctrl+P).

Sur le disque, votre sauvegarde est un dossier normal (`VaultMove\data\...`, avec les anciennes versions dans
`VaultMove\_versions\`). Vous pouvez l’ouvrir avec l’Explorateur de fichiers, même sans VaultMove.

Les **anciennes versions** sont gardées ainsi : toutes celles des dernières 24 heures, une par jour pendant un mois,
puis une par semaine. La dernière copie de chaque fichier est toujours gardée. Vous pouvez limiter leur durée dans
les Réglages.

## 3. Libérer de l’espace

Libérer de l’espace retire les originaux de votre PC une fois qu’ils sont en sécurité sur le disque de sauvegarde.
Ensuite, **le disque de sauvegarde garde la seule copie** : prenez-le au sérieux et rangez le disque en lieu sûr.

Pour l’activer, sur la page **Sauvegarde**, activez **Libérer de l’espace**, choisissez le nombre de jours,
confirmez, et regardez l’**aperçu** : il liste chaque fichier qui serait retiré. Rien n’est retiré avant que vous
l’ayez vu.

Un fichier n’est retiré que si tout ceci est vrai :

- il n’a pas changé depuis le nombre de jours choisi ;
- il a été sauvegardé lors d’une exécution **précédente** (la toute première sauvegarde ne libère donc jamais rien) ;
- sa copie sur le disque est relue et correspond, et le fichier sur votre PC est relu et correspond, juste avant de
  le retirer ;
- ce n’est pas un lien, un fichier système ou en lecture seule, ni un fichier dans un dossier exclu, protégé ou
  cloud (voir plus bas).

Pendant la **première semaine**, les fichiers libérés vont dans la **Corbeille**, pour pouvoir revenir en arrière
facilement. Vous pouvez changer ça dans Réglages → **Fichiers libérés**.

## 4. Dossiers cloud (OneDrive, Dropbox…)

Les dossiers synchronisés avec OneDrive, Dropbox, Google Drive, iCloud ou un autre service sont **sauvegardés comme
les autres**. Par défaut, VaultMove **n’y libère jamais d’espace** : supprimer un fichier là le supprime aussi dans
le cloud et sur vos autres appareils.

Si vous y tenez : Réglages → **Dossiers cloud (OneDrive…)** → **Sauvegarder et libérer de l’espace (supprime aussi
du cloud)**. VaultMove vous demande d’abord de confirmer. Même alors, les fichiers uniquement en ligne (pas
téléchargés sur ce PC) ne sont jamais touchés. La liste des dossiers de la page Sauvegarde indique le réglage
appliqué à chaque dossier cloud.

## 5. Restaurer des fichiers

Ouvrez **Parcourir et restaurer** (Ctrl+2).

- Choisissez un dossier en haut à droite, puis une date sur la **frise** à droite (ou avec les flèches haut et bas).
  La liste montre le dossier tel qu’il était à ce moment-là.
- Chaque fichier a un état : **Sur ce PC**, seulement sur le disque de sauvegarde (par exemple après Libérer de
  l’espace), ou ancienne version.
- Sélectionnez des fichiers ou des dossiers, puis :
  - **Restaurer** (Ctrl+R) les remet à leur place ;
  - **Restaurer vers…** (Ctrl+Maj+R) vous laisse choisir un autre dossier ;
  - ou faites-les glisser vers l’Explorateur (c’est toujours une copie, jamais un déplacement).
- La restauration n’écrase jamais rien : si un fichier du même nom existe, le fichier restauré est enregistré sous
  `nom.restored.ext`. Chaque fichier restauré est vérifié par rapport à la sauvegarde.
- **Rechercher dans toutes les versions** (Ctrl+F) trouve un fichier par son nom dans toutes les sauvegardes.
- **Où est-il ?** (Ctrl+I) montre l’historique d’un fichier : quand il a été copié, modifié, libéré ou restauré.

## 6. Mises à jour

- **Réglages → Rechercher des mises à jour…** cherche une nouvelle version sur GitHub. S’il y en a une, vous voyez
  les nouveautés, puis **Télécharger et installer** la télécharge, la compare à sa somme de contrôle SHA-256 publiée
  et met VaultMove à jour sur place. Vos réglages et vos sauvegardes sont conservés. La mise à jour ne s’installe pas
  pendant une sauvegarde.
- **Rechercher les mises à jour automatiquement** (Réglages, désactivé par défaut, à partir de la version 1.2.0) :
  VaultMove vérifie une fois par jour. Quand une nouvelle version existe, vous recevez une notification et un bandeau
  s’affiche en haut de la fenêtre avec un bouton **Mettre à jour**, qui ouvre la même fenêtre. Rien n’est téléchargé
  avant que vous cliquiez sur **Télécharger et installer**.
- Ce sont les seuls moments où VaultMove utilise Internet. Il ne contacte que
  `api.github.com/repos/12isk/VaultMove` et les téléchargements des versions de ce projet, et n’envoie aucune donnée
  personnelle.

## 7. Réglages utiles

Ouvrez les Réglages avec l’icône d’engrenage ou Ctrl+, (Ctrl+virgule).

| Réglage | Effet |
|---|---|
| Sauvegarder | Fréquence : de toutes les 15 minutes à une fois par jour (par défaut : toutes les heures). |
| Sauvegarder quand le disque de sauvegarde est branché | Lance une sauvegarde quand vous branchez le disque. |
| Lancer VaultMove avec Windows | Le démarre dans la zone de notification à l’ouverture de session. |
| Pause sur batterie en dessous de | Saute les sauvegardes quand la batterie est faible (30 % par défaut). |
| Fichiers ouverts | Permet à Sauvegarder maintenant de copier les fichiers ouverts (demande l’autorisation administrateur). |
| Garder les anciennes versions | Toujours (avec espacement dans le temps), ou de 1 an à 1 mois. |
| Fichiers libérés | Corbeille pendant la première semaine (par défaut), toujours, ou suppression définitive. |
| Dossiers cloud (OneDrive…) | Sauvegarder seulement (par défaut), ou aussi libérer de l’espace. Voir la partie 4. |
| Langue | Comme Windows, anglais ou français (après un redémarrage). |
| Ne jamais sauvegarder | Motifs à ignorer, un par ligne, comme `*.iso` ou `Projets/build/**`. |
| Rechercher les mises à jour automatiquement | Vérification quotidienne, désactivée par défaut. Voir la partie 6. |

Autres boutons : **Supprimer les anciennes versions…** (libère de la place sur le disque ; la dernière copie de
chaque fichier est gardée), **Reconstruire l’index…** (si l’index de la sauvegarde est abîmé) et **Ouvrir le dossier
des journaux**.

Raccourcis clavier : appuyez sur **Ctrl+/** dans la fenêtre pour la liste complète.

Plus de détails (en anglais) : [README](../README.md) · [Règles de sécurité](../SAFETY.md) ·
[Nouveautés](../CHANGELOG.md)
