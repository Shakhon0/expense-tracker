// Fills the contact address and operator name from the server settings into the privacy
// and account deletion pages. The words around them come from data attributes, so each
// language's page stays one plain file. A page may have only some of these places.
(function () {
  var main = document.querySelector("main");
  var line = document.getElementById("contactLine");
  function el(id) { return document.getElementById(id); }
  fetch("/auth/config").then(function (r) { return r.json(); }).then(function (c) {
    if (c.password_reset_email && el("forgotLine")) el("forgotLine").hidden = false; // only when reset emails work
    if (c.operator_name && el("operator")) el("operator").textContent = (main.dataset.operatorPrefix || "") + c.operator_name;
    if (c.contact_email) {
      var a = el("contactLink");
      if (a) { a.href = "mailto:" + c.contact_email; a.textContent = c.contact_email; }
      if (el("contactShort")) el("contactShort").textContent = (main.dataset.contactPrefix || "") + c.contact_email;
    } else if (line) {
      line.hidden = true;
    }
  }).catch(function () { if (line) line.hidden = true; });
})();
