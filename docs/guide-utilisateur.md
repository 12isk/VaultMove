# Guide d’utilisation de VaultMove

VaultMove sauvegarde les dossiers de votre choix sur un disque externe et garde les anciennes versions de vos
fichiers. Si vous le voulez, il peut aussi libérer de l’espace sur votre PC en retirant les originaux qui sont déjà
en sécurité sur le disque.

*In English: [User guide](user-guide.md).*

- [1. Installer et configurer](#1-installer-et-configurer)
- [2. Au quotidien](#2-au-quotidien)
- [3. Libérer de l’espace](#3-libérer-de-lespace)
- [4. Dossiers cloud (OneDrive, Dropbox…)](#4-dossiers-cloud-onedrive-dropbox)
- [5. Restaurer des fichiers](#5-restaurer-des-fichiers)
- [6. Mises à jour](#6-mises-à-jour)
- [7. Réglages utiles](#7-réglages-utiles)
- [8. Nettoyage](#8-nettoyage)

## 1. Installer et configurer

1. Téléchargez VaultMove depuis la [dernière version](https://github.com/12isk/VaultMove/releases/latest). Il en
   existe deux. `VaultMove-Setup-x.y.z.exe` est l’installeur, celui qui convient à la plupart des gens.
   `VaultMove-Portable-x.y.z.exe` est un seul exe qui garde ses réglages dans un dossier à côté de lui : vous pouvez
   le lancer depuis une clé USB.
2. Windows peut afficher *Windows a protégé votre ordinateur*, parce que VaultMove n’est pas encore signé. Cliquez
   sur **Informations complémentaires**, puis sur **Exécuter quand même**. Si vous voulez vérifier le fichier avant,
   comparez son SHA-256 avec `SHA256SUMS.txt` sur la page de la version (dans PowerShell :
   `Get-FileHash .\VaultMove-Setup-x.y.z.exe`).
3. L’assistant de configuration a trois étapes.
   - D’abord, vous choisissez le disque de sauvegarde. Prenez un disque USB ou un SSD externe. VaultMove reconnaît
     le disque lui-même et pas sa lettre : il le retrouve même si Windows lui en donne une autre. Il refuse un disque
     situé sur le même disque physique que vos fichiers, sauf si vous l’autorisez, car une seule panne ferait alors
     perdre les deux copies.
   - Ensuite, vous choisissez quoi sauvegarder, par exemple Documents et Images. Vous pourrez modifier la liste plus
     tard.
   - La dernière étape demande s’il faut libérer de l’espace. Dans le doute, laissez désactivé ; vous pourrez
     l’activer plus tard (partie 3).
4. Cliquez sur **Lancer la sauvegarde**. La première sauvegarde copie tout, elle prend donc du temps. Ensuite,
   VaultMove ne copie que ce qui a changé.

## 2. Au quotidien

VaultMove reste dans la zone de notification, près de l’horloge. Fermer la fenêtre ne l’arrête pas ; pour
l’arrêter, faites un clic droit sur son icône et choisissez **Quitter VaultMove**.

Par défaut, il sauvegarde toutes les heures et chaque fois que vous branchez le disque de sauvegarde. Vous pouvez
aussi cliquer sur **Sauvegarder maintenant** (Ctrl+B) quand vous voulez. Si le disque n’a pas été branché depuis
7 jours, une notification vous le rappelle.

Sur un portable, les sauvegardes se mettent en pause quand la batterie descend sous 30 %. Elles tournent aussi en
priorité basse, pour que le PC reste réactif pendant ce temps.

**Sauvegarder maintenant** peut copier les fichiers ouverts dans d’autres programmes. Pour ça, VaultMove prend un
instantané Windows, qui demande l’autorisation administrateur : Windows vous la demande d’abord. Les sauvegardes
planifiées ne demandent jamais rien : elles passent les fichiers ouverts et réessaient la fois suivante.

Pour voir ce que ferait la prochaine sauvegarde sans rien changer, cliquez sur **Aperçu…** (Ctrl+P).

Sur le disque, la sauvegarde est un dossier ordinaire : les fichiers actuels sont dans `VaultMove\data\...` et les
anciennes versions dans `VaultMove\_versions\`. L’Explorateur de fichiers peut l’ouvrir, que VaultMove soit installé
ou non.

VaultMove garde toutes les versions des dernières 24 heures, puis une par jour pendant un mois, puis une par
semaine. Il garde toujours la dernière copie de chaque fichier. Si vous ne voulez pas garder les versions
indéfiniment, fixez une limite dans les Réglages.

## 3. Libérer de l’espace

Libérer de l’espace retire les originaux de votre PC une fois qu’ils sont en sécurité sur le disque de sauvegarde. À
partir de là, le disque garde la seule copie de ces fichiers : rangez-le en lieu sûr et ne le reformatez pas.

Pour l’activer, allez sur la page Sauvegarde, activez **Libérer de l’espace**, choisissez le nombre de jours et
confirmez. VaultMove affiche alors un aperçu de chaque fichier qu’il retirerait, et ne retire rien avant que vous
ayez vu cette liste.

Un fichier n’est retiré que si tout ceci est vrai :

- il n’a pas changé depuis le nombre de jours choisi ;
- il a été sauvegardé lors d’une exécution précédente, ce qui veut dire que la toute première sauvegarde ne libère
  jamais rien ;
- juste avant de le retirer, VaultMove relit la copie sur le disque et le fichier sur votre PC, et les deux
  correspondent ;
- ce n’est pas un lien ni un fichier système ou en lecture seule, et il n’est pas dans un dossier exclu, protégé ou
  cloud (voir la partie 4).

Pendant la première semaine, les fichiers libérés vont dans la Corbeille, ce qui permet de rattraper facilement une
erreur. Vous pouvez changer ça dans Réglages → **Fichiers libérés**.

## 4. Dossiers cloud (OneDrive, Dropbox…)

VaultMove sauvegarde les dossiers synchronisés avec OneDrive, Dropbox, Google Drive, iCloud ou un autre service,
comme n’importe quel autre dossier. Par défaut, il n’y libère pas d’espace, parce que supprimer un fichier là le
supprime aussi dans le cloud et sur vos autres appareils.

Si vous le voulez quand même, allez dans Réglages → **Dossiers cloud (OneDrive…)** et choisissez **Sauvegarder et
libérer de l’espace (supprime aussi du cloud)**. VaultMove vous demande d’abord de confirmer. Même dans ce cas, il ne
touche jamais aux fichiers uniquement en ligne, qui ne sont pas téléchargés sur ce PC. La liste des dossiers de la
page Sauvegarde indique le réglage utilisé par chaque dossier cloud.

## 5. Restaurer des fichiers

Ouvrez **Parcourir et restaurer** (Ctrl+2). Choisissez un dossier en haut à droite, puis une date sur la frise à
droite (les flèches haut et bas du clavier marchent aussi). La liste montre alors le dossier tel qu’il était à ce
moment-là.

Chaque fichier a un état. « Sur ce PC » veut dire qu’il est encore sur votre ordinateur. Les autres sont seulement
sur le disque de sauvegarde (par exemple après Libérer de l’espace) ou sont d’anciennes versions.

Sélectionnez des fichiers ou des dossiers, puis cliquez sur **Restaurer** (Ctrl+R) pour les remettre à leur place,
ou sur **Restaurer vers…** (Ctrl+Maj+R) pour choisir un autre dossier. Vous pouvez aussi les faire glisser vers
l’Explorateur : ça fait toujours une copie, jamais un déplacement hors de la sauvegarde.

Une restauration n’écrase jamais rien. Si un fichier du même nom existe déjà, VaultMove enregistre le fichier
restauré sous `nom.restored.ext`. Il vérifie chaque fichier restauré par rapport à la sauvegarde.

Pour trouver un fichier par son nom dans toutes les sauvegardes, utilisez **Rechercher dans toutes les versions**
(Ctrl+F). Pour voir l’historique d’un fichier (quand il a été copié, modifié, libéré ou restauré), sélectionnez-le
et cliquez sur **Où est-il ?** (Ctrl+I).

## 6. Mises à jour

Dans les Réglages, **Rechercher des mises à jour…** cherche une nouvelle version sur GitHub. S’il y en a une, il
affiche les nouveautés. **Télécharger et installer** la télécharge, la compare à la somme de contrôle publiée avec
la version, puis met VaultMove à jour sur place. Vous gardez vos réglages et vos sauvegardes. La mise à jour ne
s’installe pas pendant une sauvegarde.

Depuis la version 1.2.0, les Réglages ont aussi **Rechercher les mises à jour automatiquement**, désactivé tant que
vous ne l’activez pas. Une fois activé, VaultMove vérifie une fois par jour. Quand une nouvelle version sort, vous
recevez une notification et un bandeau s’affiche en haut de la fenêtre. Son bouton **Mettre à jour** ouvre la même
fenêtre, et rien n’est téléchargé avant que vous cliquiez sur **Télécharger et installer**.

Ce sont les seuls moments où VaultMove va sur Internet. Il ne contacte que `api.github.com/repos/12isk/VaultMove` et
les téléchargements des versions de ce projet, et n’envoie aucune donnée personnelle.

## 7. Réglages utiles

Ouvrez les Réglages avec l’icône d’engrenage ou Ctrl+, (Ctrl+virgule).

| Réglage | Effet |
|---|---|
| Apparence | Clair ou sombre, la matière des fenêtres (Opaque, Doux, Givré ou Verre), la force du flou et la couleur d’accentuation. Les changements se voient tout de suite ; Annuler les retire. |
| Sauvegarder | La fréquence des sauvegardes, de toutes les 15 minutes à une fois par jour. Par défaut, toutes les heures. |
| Sauvegarder quand le disque de sauvegarde est branché | Lance une sauvegarde dès que vous branchez le disque. |
| Lancer VaultMove avec Windows | Démarre VaultMove dans la zone de notification à l’ouverture de session. |
| Pause sur batterie en dessous de | Saute les sauvegardes quand la batterie est faible (30 % par défaut). |
| Fichiers ouverts | Permet à Sauvegarder maintenant de copier les fichiers ouverts. Windows demande l’autorisation administrateur à chaque fois. |
| Garder les anciennes versions | Toujours (en gardant moins de versions à mesure qu’elles vieillissent), ou une limite de 1 an à 1 mois. |
| Fichiers libérés | Corbeille pendant la première semaine (par défaut), toujours la Corbeille, ou suppression définitive. |
| Dossiers cloud (OneDrive…) | Sauvegarder seulement (par défaut), ou aussi libérer de l’espace. Voir la partie 4. |
| Langue | Comme Windows, anglais ou français. Le changement s’applique après un redémarrage. |
| Ne jamais sauvegarder | Les motifs à ignorer, un par ligne, comme `*.iso` ou `Projets/build/**`. |
| Rechercher les mises à jour automatiquement | Une vérification quotidienne des nouvelles versions, désactivée par défaut. Voir la partie 6. |

Les Réglages ont aussi trois boutons. **Supprimer les anciennes versions…** libère de la place sur le disque, en
gardant toujours la dernière copie de chaque fichier. **Reconstruire l’index…** sert quand l’index de la sauvegarde
est abîmé. **Ouvrir le dossier des journaux** ouvre les journaux.

Pour les raccourcis clavier, appuyez sur Ctrl+/ dans la fenêtre principale.

## 8. Nettoyage

La page **Nettoyage** (Ctrl+3) trouve les fichiers que les applications laissent derrière elles et peuvent recréer : les
caches de uv, npm et pip, les anciens installateurs de Notion, les rapports de plantage et les fichiers temporaires de
plus de 7 jours. Le disque de sauvegarde n’est pas nécessaire.

Cochez ce que vous voulez supprimer, puis cliquez sur **Nettoyer**. Ces fichiers sont supprimés définitivement, sans
passer par la Corbeille. Ce qui est récent ou utilisé est gardé. L’espace récupéré peut différer un peu de la taille
affichée.

VaultMove fait une analyse par semaine, et une analyse ne fait que regarder. Vous recevez une notification à partir de
1 Go à nettoyer. Pour nettoyer un élément après chaque analyse hebdomadaire, activez son bouton **Auto**.

**Autres éléments à supprimer** montre les caches d’applications, les restes d’installation et les paquets de projets
que vous n’utilisez plus, les meilleurs d’abord. Cochez ce que vous voulez, puis cliquez sur **Supprimer**. C’est
définitif. Votre code reste, mais il faut réinstaller les paquets d’un projet avant de le relancer. Fermez une
application avant de supprimer son cache.

**À vous de voir** montre les gros fichiers pas ouverts depuis des mois, ceux qui ressemblent à des copies et les anciens
modèles d’IA. Vos fichiers vont dans la Corbeille, vous pouvez donc les récupérer ; videz-la pour libérer l’espace. Les
caches, les paquets et les modèles d’IA sont supprimés définitivement. Ce qui se trouve dans un dossier sauvegardé ou
synchronisé ne peut pas être coché.

**Applications peu utilisées** a un bouton **Désinstaller** qui ouvre le programme de désinstallation de l’application.

Pendant la suppression, le bouton montre le pourcentage et le temps restant. **Arrêter** termine d’abord le dossier en
cours.

**Compter les lancements d’applications** est désactivé par défaut. Activé, VaultMove note une fois par minute quels
programmes tournent, pour savoir ce que vous utilisez vraiment. Les chiffres restent sur votre PC et sont supprimés si
vous désactivez l’option.

Plus de détails (en anglais) : [README](../README.md) · [Règles de sécurité](../SAFETY.md) ·
[Nouveautés](../CHANGELOG.md)
