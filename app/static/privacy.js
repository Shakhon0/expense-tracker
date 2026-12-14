// Fills the contact address and operator name from the server settings into the privacy page.
// The words around them come from data attributes, so each language's page stays one plain file.
(function () {
  var main = document.querySelector("main");
  var line = document.getElementById("contactLine");
  fetch("/auth/config").then(function (r) { return r.json(); }).then(function (c) {
    if (c.operator_name) document.getElementById("operator").textContent = main.dataset.operatorPrefix + c.operator_name;
    if (c.contact_email) {
      var a = document.getElementById("contactLink");
      a.href = "mailto:" + c.contact_email;
      a.textContent = c.contact_email;
      document.getElementById("contactShort").textContent = main.dataset.contactPrefix + c.contact_email;
    } else {
      line.hidden = true;
    }
  }).catch(function () { line.hidden = true; });
})();
