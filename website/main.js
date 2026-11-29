// VaultMove website: language (EN/FR), light/dark toggle, latest-release links, gentle fade-ins.
// No dependencies, no build step, no tracking. English text lives in index.html; French is below.
(function () {
  "use strict";
  var REPO = "12isk/VaultMove";
  var root = document.documentElement;

  var FR = {
    "skip": "Aller au contenu",
    "nav.features": "Fonctions", "nav.screens": "Captures", "nav.safety": "Sécurité", "nav.faq": "FAQ",
    "nav.guide": "Guide", "nav.download": "Télécharger",
    "hero.eyebrow": "Sauvegarde pour Windows 10 et 11",
    "hero.title": "Chaque version gardée.<br>De la place libérée, seulement sans risque.",
    "hero.lede": "VaultMove sauvegarde vos dossiers sur un disque externe et garde les anciennes versions, comme une machine à remonter le temps pour vos fichiers. Quand vous voulez récupérer de la place, il libère de l’espace sur votre PC, mais seulement pour les fichiers qu’il a d’abord vérifiés sur le disque.",
    "hero.download": "Télécharger pour Windows", "hero.github": "Voir sur GitHub",
    "hero.meta": "Gratuit · Sans compte · Sans télémétrie",
    "feat.eyebrow": "Ce qu’il fait", "feat.title": "Réglé une fois. Il continue tout seul.",
    "feat.1.t": "Sauvegarde avec versions",
    "feat.1.d": "Toutes les heures, ou quand vous branchez le disque, VaultMove copie ce qui a changé. Les anciennes versions sont gardées : tout ce qui date de moins d’un jour, une par jour pendant un mois, puis une par semaine. La dernière copie d’un fichier n’est jamais supprimée.",
    "feat.2.t": "Libérer de l’espace, vérifié",
    "feat.2.d": "Facultatif, et désactivé tant que vous ne l’activez pas. Un fichier n’est retiré de votre PC que s’il n’a pas changé depuis le nombre de jours choisi, que sa copie sur le disque a été relue et correspond, et qu’il a été sauvegardé lors d’une exécution précédente. La première semaine, les fichiers libérés vont dans la Corbeille.",
    "feat.3.t": "Sans risque avec le cloud",
    "feat.3.d": "OneDrive, Dropbox et les autres dossiers synchronisés sont sauvegardés, mais VaultMove n’y libère jamais d’espace : supprimer là supprimerait aussi dans le cloud et sur vos autres appareils. Vous pouvez l’autoriser, après un avertissement clair. Les fichiers uniquement en ligne ne sont jamais touchés.",
    "feat.4.t": "Restaurer avec une frise",
    "feat.4.d": "Parcourez vos dossiers tels qu’ils étaient à n’importe quelle date, cherchez dans toutes les versions et voyez où un fichier est passé. La restauration vérifie chaque fichier et n’écrase jamais ce que vous avez : la copie restaurée est enregistrée à côté.",
    "feat.more": "Autres fonctions",
    "chip.1": "Dans la zone de notification", "chip.2": "Copie les fichiers ouverts (sur demande)",
    "chip.3": "Pause sur batterie faible", "chip.4": "Fichiers ordinaires sur le disque",
    "chip.5": "Installeur ou portable", "chip.6": "Anglais et français", "chip.7": "Clair et sombre",
    "chip.8": "Raccourcis clavier",
    "shots.eyebrow": "Captures", "shots.title": "Deux pages. Rien à apprendre.",
    "shots.1.t": "Parcourir et restaurer",
    "shots.1.d": "Choisissez une date sur la frise et le dossier montre ce qu’il contenait alors. Chaque fichier indique s’il est encore sur ce PC, seulement sur le disque de sauvegarde, ou s’il s’agit d’une ancienne version. Sélectionnez des fichiers et cliquez sur Restaurer, ou faites-les glisser.",
    "shots.2.t": "Vous prévient d’une nouvelle version",
    "shots.2.d": "Si vous activez <em>Rechercher les mises à jour automatiquement</em>, VaultMove vérifie une fois par jour et affiche un bandeau quand une nouvelle version sort. Cliquez sur Mettre à jour pour voir les nouveautés ; rien n’est téléchargé sans votre accord.",
    "safe.eyebrow": "Sécurité", "safe.title": "Pensé pour le jour où la sauvegarde est la seule copie.",
    "safe.sub": "Une fois un fichier libéré, le disque en garde la seule copie. Les règles passent donc en premier, et chacune est vérifiée par des tests automatiques à chaque build.",
    "safe.1.t": "Vérifié deux fois avant toute suppression",
    "safe.1.d": "La copie sur le disque et le fichier sur votre PC sont relus et comparés juste avant, avec un accès qui empêche les autres programmes de modifier le fichier pendant ce temps.",
    "safe.2.t": "Désactivé tant que vous ne dites rien",
    "safe.2.d": "Libérer de l’espace doit être activé, confirmé, puis prévisualisé. L’aperçu liste chaque fichier qui serait retiré.",
    "safe.3.t": "Résiste aux plantages",
    "safe.3.d": "Les copies sont écrites dans un fichier temporaire, vérifiées, puis mises en place. Un journal termine ou annule toute étape interrompue par un plantage ou un câble débranché.",
    "safe.4.t": "Rien n’est jamais écrasé",
    "safe.4.d": "Les fichiers modifiés gardent leurs anciennes versions. Une restauration ne remplace jamais un fichier existant. Glisser un fichier hors de VaultMove fait toujours une copie.",
    "safe.5.t": "Une trace de tout",
    "safe.5.d": "Chaque copie, version et suppression est inscrite dans un journal non modifiable : « où est passé mon fichier ? » a toujours une réponse.",
    "safe.6.t": "Vos fichiers restent à vous",
    "safe.6.d": "Les sauvegardes sont des fichiers et dossiers ordinaires, lisibles sans VaultMove. Pas de compte, pas de cloud, pas de télémétrie. Le seul usage du réseau est la recherche de mises à jour sur GitHub.",
    "safe.link": "Lire chaque règle et le test qui la vérifie (en anglais) →",
    "faq.eyebrow": "FAQ", "faq.title": "Questions",
    "faq.1.q": "De quoi ai-je besoin ?",
    "faq.1.a": "Un PC sous Windows 10 ou 11 (64 bits) et un disque externe assez grand pour vos dossiers. VaultMove refuse une sauvegarde sur le même disque que vos fichiers, sauf si vous l’autorisez, et n’y libère alors jamais d’espace.",
    "faq.2.q": "Va-t-il supprimer mes fichiers ?",
    "faq.2.a": "Pas tant que vous n’activez pas Libérer de l’espace, que vous ne le confirmez pas et que vous n’avez pas vu l’aperçu. Même alors, il ne retire que les fichiers inchangés depuis le nombre de jours choisi et dont la copie sur le disque vient d’être vérifiée. La première semaine, ils vont dans la Corbeille.",
    "faq.3.q": "Et avec OneDrive ?",
    "faq.3.a": "OneDrive et les autres dossiers cloud sont sauvegardés comme les autres. Par défaut, VaultMove n’y libère jamais d’espace. Si vous le choisissez, les Réglages expliquent d’abord qu’un fichier libéré disparaît aussi de OneDrive en ligne et de vos autres appareils.",
    "faq.4.q": "Est-ce qu’il se connecte à Internet ?",
    "faq.4.a": "Seulement pour chercher une nouvelle version sur GitHub : quand vous cliquez sur Rechercher des mises à jour, ou une fois par jour si vous activez la recherche automatique (désactivée par défaut). Les téléchargements n’ont lieu que sur votre clic et sont comparés à une somme de contrôle SHA-256 publiée.",
    "faq.5.q": "Windows dit qu’il a « protégé mon PC ». C’est normal ?",
    "faq.5.a": "Oui, pour l’instant. VaultMove n’est pas encore signé, donc SmartScreen avertit pour un nouveau téléchargement. Cliquez sur Informations complémentaires, puis Exécuter quand même. Vous pouvez d’abord comparer le fichier avec SHA256SUMS.txt sur la page de la version.",
    "faq.6.q": "Puis-je ouvrir ma sauvegarde sans VaultMove ?",
    "faq.6.a": "Oui. Le disque contient des fichiers normaux dans des dossiers normaux, avec les anciennes versions dans un dossier <code>_versions</code>. N’importe quel explorateur de fichiers peut les lire.",
    "faq.7.q": "Installeur ou portable ?",
    "faq.7.a": "L’installeur ajoute VaultMove au menu Démarrer et garde les réglages dans votre profil. L’exe portable fonctionne de n’importe où, une clé USB par exemple, et garde ses réglages à côté de lui. Les deux se mettent à jour de la même façon.",
    "dl.eyebrow": "Télécharger", "dl.title": "Obtenir VaultMove", "dl.sub": "Windows 10 et 11, 64 bits",
    "dl.1.t": "Installeur", "dl.1.d": "Conseillé. Ajoute VaultMove au menu Démarrer et peut le lancer avec Windows.",
    "dl.1.b": "Télécharger l’installeur",
    "dl.2.t": "Portable", "dl.2.d": "Un seul fichier, rien à installer. Garde ses réglages dans un dossier à côté.",
    "dl.2.b": "Télécharger la version portable",
    "dl.sums": "SHA256SUMS.txt", "dl.changelog": "Nouveautés (en anglais)", "dl.all": "Toutes les versions",
    "dl.guide": "Guide d’utilisation",
    "foot.source": "Code source", "foot.guide": "Guide", "foot.changelog": "Nouveautés",
    "foot.safety": "Règles de sécurité", "foot.issues": "Signaler un problème",
    "theme": "Passer en clair ou en sombre",
    "alt.backup": "La page Sauvegarder de VaultMove : sauvegardé à l’instant, les cartes Ce PC et Disque de sauvegarde, Libérer de l’espace activé pour les fichiers de plus de 30 jours, et deux dossiers sauvegardés.",
    "alt.backupDark": "La page Sauvegarder de VaultMove en mode sombre.",
    "alt.restore": "Parcourir et restaurer : le dossier Projects avec quatre fichiers marqués Sur ce PC, une frise à droite et une barre Restaurer en bas.",
    "alt.restoreDark": "Parcourir et restaurer en mode sombre, avec la frise à droite.",
    "alt.banner": "La page Sauvegarder avec un bandeau en haut : une nouvelle version est disponible, avec les boutons Plus tard et Mettre à jour.",
    "alt.bannerDark": "Le même bandeau de mise à jour en mode sombre.",
    "version": "Version %1", "latest": "Dernière version"
  };
  var GUIDE = {
    en: "https://github.com/" + REPO + "/blob/main/docs/user-guide.md",
    fr: "https://github.com/" + REPO + "/blob/main/docs/guide-utilisateur.md"
  };

  // ---------------------------------------------------------------- language
  var EN = {};
  var lang = root.getAttribute("lang") === "fr" ? "fr" : "en";
  var release = null;

  function each(sel, fn) { Array.prototype.forEach.call(document.querySelectorAll(sel), fn); }

  each("[data-i18n]", function (el) { EN[el.getAttribute("data-i18n")] = el.innerHTML; });
  each("[data-i18n-alt]", function (el) { EN["alt:" + el.getAttribute("data-i18n-alt")] = el.alt; });
  each("[data-i18n-aria]", function (el) { EN["aria:" + el.getAttribute("data-i18n-aria")] = el.getAttribute("aria-label"); });

  function t(key) { return lang === "fr" && FR[key] != null ? FR[key] : null; }

  function applyLang() {
    root.setAttribute("lang", lang);
    each("[data-i18n]", function (el) {
      var k = el.getAttribute("data-i18n");
      el.innerHTML = t(k) != null ? t(k) : EN[k];
    });
    each("[data-i18n-alt]", function (el) {
      var k = el.getAttribute("data-i18n-alt");
      el.alt = t("alt." + k.split(".").pop()) || t(k) || EN["alt:" + k];
    });
    each("[data-i18n-aria]", function (el) {
      var k = el.getAttribute("data-i18n-aria");
      el.setAttribute("aria-label", t(k) || EN["aria:" + k]);
    });
    each("[data-guide]", function (el) { el.href = GUIDE[lang]; });
    var btn = document.getElementById("lang-toggle");
    btn.textContent = lang === "fr" ? "EN" : "FR";
    btn.setAttribute("aria-label", lang === "fr" ? "English" : "Français");
    document.title = lang === "fr"
      ? "VaultMove : sauvegarde avec versions pour Windows, qui libère de l’espace sans risque"
      : "VaultMove: versioned backup for Windows that can free up space safely";
    showVersion();
  }

  document.getElementById("lang-toggle").addEventListener("click", function () {
    lang = lang === "fr" ? "en" : "fr";
    try { localStorage.setItem("vm-lang", lang); } catch (e) {}
    applyLang();
  });

  // ---------------------------------------------------------------- theme
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  function isDark() {
    var a = root.getAttribute("data-theme");
    return a === "dark" || (a !== "light" && mq && mq.matches);
  }
  document.getElementById("theme-toggle").addEventListener("click", function () {
    var next = isDark() ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("vm-theme", next); } catch (e) {}
  });

  // ---------------------------------------------------------------- latest release
  function mb(bytes) { return bytes ? "· " + Math.round(bytes / 1e6) + " MB" : ""; }

  function showVersion() {
    var text = release ? (t("version") || "Version %1").replace("%1", release.version)
                       : (t("latest") || "Latest release");
    each("[data-version]", function (el) { el.textContent = text; });
  }

  function useRelease(r) {
    release = r;
    each("[data-asset]", function (el) {
      var a = r.assets[el.getAttribute("data-asset")];
      if (a) el.href = a.url;
    });
    each("[data-size]", function (el) {
      var a = r.assets[el.getAttribute("data-size")];
      el.textContent = a ? mb(a.size) : "";
    });
    showVersion();
  }

  function parse(data) {
    var out = { version: String(data.tag_name || "").replace(/^v/i, ""), assets: {} };
    (data.assets || []).forEach(function (a) {
      var url = a.browser_download_url || "";
      if (url.indexOf("https://github.com/" + REPO + "/releases/download/") !== 0) return;
      var kind = /^VaultMove-Setup-[\d.]+\.exe$/.test(a.name) ? "setup"
               : /^VaultMove-Portable-[\d.]+\.exe$/.test(a.name) ? "portable"
               : a.name === "SHA256SUMS.txt" ? "sums" : null;
      if (kind) out.assets[kind] = { url: url, size: a.size };
    });
    return out;
  }

  function loadRelease() {
    try {
      var cached = JSON.parse(sessionStorage.getItem("vm-release") || "null");
      if (cached && Date.now() - cached.at < 3600e3) { useRelease(cached.r); return; }
    } catch (e) {}
    if (!window.fetch) return;
    fetch("https://api.github.com/repos/" + REPO + "/releases/latest", { headers: { Accept: "application/vnd.github+json" } })
      .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
      .then(function (data) {
        var r = parse(data);
        if (!r.version) return;
        useRelease(r);
        try { sessionStorage.setItem("vm-release", JSON.stringify({ at: Date.now(), r: r })); } catch (e) {}
      })
      .catch(function () { /* links keep pointing at the latest release page */ });
  }

  // ---------------------------------------------------------------- fade-ins
  function reveal() {
    var items = document.querySelectorAll(".reveal");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce || !("IntersectionObserver" in window)) {
      each(".reveal", function (el) { el.classList.add("in"); });
      return;
    }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -40px 0px", threshold: 0.01 });
    Array.prototype.forEach.call(items, function (el) { io.observe(el); });
  }

  applyLang();
  reveal();
  loadRelease();
})();
