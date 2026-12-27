// Interface languages. Russian is the source language: its texts are the keys of every dictionary.
// Loaded before everything else; the chosen language's dictionary is loaded right after this file.
(function () {
  "use strict";
  var LANGS = {
    ru: { name: "Русский",   locale: "ru-RU" },
    en: { name: "English",   locale: "en-GB" },
    cs: { name: "Čeština",   locale: "cs-CZ" },
    zh: { name: "中文",       locale: "zh-CN" },
    es: { name: "Español",   locale: "es-ES" },
    hi: { name: "हिन्दी",      locale: "hi-IN" },
    fr: { name: "Français",  locale: "fr-FR" },
    ar: { name: "العربية",    locale: "ar-u-nu-latn", rtl: true }, // Latin digits: amounts are typed with them
    pt: { name: "Português", locale: "pt-BR" },
  };
  var KEY = "md_lang";

  function saved() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  // The start (login / sign-up) screen is in English until the person picks a language.
  // People who were already logged in before languages existed keep Russian, the only language back then.
  // A link can carry the language: "/?demo&lang=cs" opens the demo in Czech. Someone already signed in keeps theirs.
  function fromLink() {
    var m = location.search.match(/[?&]lang=(\w\w)(?:&|$)/), signedIn = false;
    try { signedIn = !!localStorage.getItem("md_token"); } catch (e) {}
    return m && LANGS[m[1]] && !signedIn ? m[1] : null;
  }
  function detect() {
    var linked = fromLink();
    if (linked) { try { localStorage.setItem(KEY, linked); } catch (e) {} return linked; }
    var s = saved();
    if (s && LANGS[s]) return s;
    var hadSession = false;
    try { hadSession = !!localStorage.getItem("md_token"); } catch (e) {}
    // People signed in before languages existed used the app in Russian: keep it for them.
    // Everyone else starts in English; it is saved right away, so signing up and reloading
    // doesn't fall into the "had a session → Russian" case above.
    var lang = hadSession ? "ru" : "en";
    try { localStorage.setItem(KEY, lang); } catch (e) {}
    return lang;
  }

  var lang = detect();
  window.LANG = lang;
  window.LANGS = LANGS;
  window.LOCALE = LANGS[lang].locale;
  window.I18N_DICT = {};
  document.documentElement.lang = lang;
  if (LANGS[lang].rtl) document.documentElement.dir = "rtl";
  // the installed app's name and icon shortcuts in the same language
  var manifest = document.querySelector('link[rel="manifest"]');
  if (manifest && lang !== "ru") manifest.href = "/manifest.webmanifest?lang=" + lang;

  window.setLang = function (code) {
    if (!LANGS[code]) return;
    try { localStorage.setItem(KEY, code); } catch (e) {}
    location.reload();
  };

  // T("Осталось {0} из {1}", a, b): the translation of the Russian text, with the values put in.
  // (Capital T: the app code already uses `t` for transactions.)
  window.T = function (key) {
    var s = window.I18N_DICT[key];
    if (typeof s !== "string" || !s) s = key;
    var args = arguments;
    return s.replace(/\{(\d+)\}/g, function (m, n) {
      var v = args[Number(n) + 1];
      return v === undefined || v === null ? "" : String(v);
    });
  };

  // Static page text: the same rules as scripts/i18n_extract.py (keep them in step).
  var SIMPLE = { B: 1, STRONG: 1, I: 1, EM: 1, CODE: 1, BR: 1, SMALL: 1, KBD: 1 };
  var SKIP = { SCRIPT: 1, STYLE: 1, svg: 1, SVG: 1, TEMPLATE: 1 };
  var ATTRS = ["aria-label", "title", "placeholder", "alt", "content"];
  var CYR = /[А-Яа-яЁё]/;
  var norm = function (s) { return s.replace(/\s+/g, " ").trim(); };

  function simpleOnly(el) {
    for (var c = el.firstElementChild; c; c = c.nextElementSibling) {
      if (!SIMPLE[c.tagName] || c.attributes.length) return false;
    }
    return true;
  }
  function ownText(el) {
    for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 3 && CYR.test(n.nodeValue)) return true;
    return false;
  }
  function walk(el, visit) {
    if (SKIP[el.tagName]) return;
    for (var a = 0; a < ATTRS.length; a++) {
      var v = el.getAttribute(ATTRS[a]);
      if (v && CYR.test(v)) visit({ kind: "attr", el: el, attr: ATTRS[a], key: norm(v) });
    }
    if (el.firstElementChild && simpleOnly(el) && ownText(el)) {
      visit({ kind: "html", el: el, key: norm(el.innerHTML) });
      return;
    }
    if (!el.firstElementChild && CYR.test(el.textContent)) {
      visit({ kind: "html", el: el, key: norm(el.innerHTML) });
      return;
    }
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3 && CYR.test(n.nodeValue)) visit({ kind: "text", node: n, key: norm(n.nodeValue) });
      else if (n.nodeType === 1) walk(n, visit);
    }
  }
  window.i18nStatic = function (collect) {
    var keys = [];
    walk(document.documentElement, function (u) {
      if (collect) { keys.push(u.key); return; }
      var tr = window.I18N_DICT[u.key];
      if (!tr) return;
      if (u.kind === "attr") u.el.setAttribute(u.attr, tr);
      else if (u.kind === "html") u.el.innerHTML = tr;  // our own dictionary file, not user input
      else {
        var v = u.node.nodeValue;
        u.node.nodeValue = v.match(/^\s*/)[0] + tr + v.match(/\s*$/)[0];
      }
    });
    return keys;
  };

  if (lang !== "ru") document.write('<script src="/static/i18n/' + lang + '.js"><\/script>');
})();
