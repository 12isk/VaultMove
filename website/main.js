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
    "hero.title": "Toutes les versions de vos fichiers, sur un disque à vous",
    "hero.lede": "VaultMove sauvegarde vos dossiers sur un disque externe et garde les anciennes versions : vous retrouvez n’importe quel fichier tel qu’il était. Plus de place ? Il peut aussi retirer les originaux déjà vérifiés sur le disque.",
    "hero.download": "Télécharger pour Windows", "hero.github": "Voir sur GitHub",
    "hero.meta": "Gratuit. Sans compte, sans pistage.",
    "feat.eyebrow": "Ce qu’il fait", "feat.title": "Réglez-le une fois, puis oubliez-le",
    "feat.1.t": "Sauvegarde avec versions",
    "feat.1.d": "Toutes les heures et dès que vous branchez le disque, il copie ce qui a changé. Les versions récentes sont toutes gardées, les plus anciennes sont espacées avec le temps.",
    "feat.2.t": "Libérer de l’espace, sans risque",
    "feat.2.d": "Désactivé tant que vous ne l’activez pas. Un fichier n’est retiré que s’il n’a pas changé depuis le nombre de jours choisi et que sa copie se relit à l’identique. La première semaine, il part dans la Corbeille.",
    "feat.3.t": "Prudent avec le cloud",
    "feat.3.d": "Les dossiers OneDrive et Dropbox sont sauvegardés, mais par défaut aucun espace n’y est libéré : y supprimer un fichier le supprime partout.",
    "feat.4.t": "Restaurer à n’importe quelle date",
    "feat.4.d": "Choisissez un jour sur la frise et retrouvez vos dossiers tels qu’ils étaient. Les fichiers restaurés se posent à côté des vôtres, jamais par-dessus.",
    "feat.more": "Autres fonctions",
    "chip.1": "Dans la zone de notification", "chip.2": "Copie les fichiers ouverts",
    "chip.3": "Pause sur batterie faible", "chip.4": "Fichiers ordinaires sur le disque",
    "chip.5": "Installeur ou portable", "chip.6": "Anglais et français", "chip.7": "Clair et sombre",
    "chip.8": "Raccourcis clavier",
    "shots.eyebrow": "Captures", "shots.title": "Deux pages, c’est toute l’application",
    "shots.1.t": "Parcourir et restaurer",
    "shots.1.d": "Choisissez une date et le dossier montre ce qu’il contenait ce jour-là. Sélectionnez des fichiers et cliquez sur Restaurer, ou faites-les glisser.",
    "shots.2.t": "Les mises à jour, quand vous voulez",
    "shots.2.d": "Activez la recherche automatique et un bandeau apparaît quand une nouvelle version sort. Rien n’est téléchargé sans votre clic.",
    "safe.eyebrow": "Sécurité", "safe.title": "Une fois l’espace libéré, le disque garde la seule copie",
    "safe.sub": "Ces règles passent donc en premier, et chaque build les teste.",
    "safe.1.t": "Deux vérifications avant toute suppression",
    "safe.1.d": "Juste avant de retirer un fichier, il relit les deux copies et les compare, fichier verrouillé.",
    "safe.2.t": "Rien n’est retiré tant que vous ne l’activez pas",
    "safe.2.d": "Vous l’activez, vous confirmez, et vous voyez d’abord l’aperçu de chaque fichier.",
    "safe.3.t": "Un plantage ne laisse pas de copie à moitié écrite",
    "safe.3.d": "Chaque copie est vérifiée avant de remplacer quoi que ce soit. Après un plantage ou un câble débranché, l’étape interrompue est terminée ou annulée.",
    "safe.4.t": "Rien n’est écrasé",
    "safe.4.d": "Les anciennes versions vont dans l’historique. Restaurer ou glisser un fichier fait toujours une copie.",
    "safe.5.t": "Chaque changement est consigné",
    "safe.5.d": "Chaque copie et suppression est inscrite dans un journal non modifiable.",
    "safe.6.t": "Lisible sans VaultMove",
    "safe.6.d": "La sauvegarde, ce sont des fichiers et dossiers ordinaires, lisibles par n’importe quel explorateur.",
    "safe.link": "Chaque règle et son test (en anglais) →",
    "faq.eyebrow": "FAQ", "faq.title": "Questions",
    "faq.1.q": "De quoi ai-je besoin ?",
    "faq.1.a": "Windows 10 ou 11 (64 bits) et un disque externe assez grand pour vos dossiers.",
    "faq.2.q": "Va-t-il supprimer mes fichiers ?",
    "faq.2.a": "Seulement si vous activez Libérer de l’espace, confirmez et regardez l’aperçu. Même là, la première semaine, ils vont dans la Corbeille.",
    "faq.3.q": "Et avec OneDrive ?",
    "faq.3.a": "Il est sauvegardé comme n’importe quel dossier, mais aucun espace n’y est libéré sauf si vous l’autorisez après un avertissement.",
    "faq.4.q": "Est-ce qu’il se connecte à Internet ?",
    "faq.4.a": "Seulement pour chercher des mises à jour sur GitHub, quand vous le demandez ou une fois par jour si vous l’activez. Les téléchargements sont vérifiés par SHA-256.",
    "faq.5.q": "Windows dit qu’il a « protégé mon PC ». C’est normal ?",
    "faq.5.a": "Oui, pour l’instant : VaultMove n’est pas encore signé. Cliquez sur Informations complémentaires, puis Exécuter quand même.",
    "faq.6.q": "Puis-je ouvrir ma sauvegarde sans VaultMove ?",
    "faq.6.a": "Oui. Ce sont des fichiers normaux dans des dossiers normaux, avec les anciennes versions dans <code>_versions</code>.",
    "faq.7.q": "Installeur ou portable ?",
    "faq.7.a": "L’installeur ajoute VaultMove au menu Démarrer. L’exe portable tourne de n’importe où, même d’une clé USB. Les deux se mettent à jour de la même façon.",
    "dl.eyebrow": "Télécharger", "dl.title": "Obtenir VaultMove", "dl.sub": "Windows 10 et 11, 64 bits",
    "dl.1.t": "Installeur", "dl.1.d": "Ajoute VaultMove au menu Démarrer et peut le lancer avec Windows.",
    "dl.1.b": "Télécharger l’installeur",
    "dl.2.t": "Portable", "dl.2.d": "Un seul exe qui tourne partout, même depuis une clé USB.",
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
