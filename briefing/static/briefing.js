/* Maakt het gesprek vlotter (zonder herladen). Zonder JavaScript werkt alles ook, via gewone formulieren. */
(function () {
  "use strict";
  // In een iframe: laat de ouderpagina weten hoe hoog de inhoud is.
  function meldHoogte() {
    if (window.parent !== window) {
      window.parent.postMessage({ site2go: "hoogte", hoogte: document.documentElement.scrollHeight }, "*");
    }
  }
  window.addEventListener("load", meldHoogte);
  if (window.ResizeObserver) new ResizeObserver(meldHoogte).observe(document.body);

  var form = document.getElementById("antwoordform");
  if (!form || !window.fetch) return;
  var gesprek = document.getElementById("gesprek");
  var veld = document.getElementById("antwoordveld");
  var knoppen = document.getElementById("knoppen");
  var balk = document.getElementById("balk");
  var bezigTpl = document.getElementById("tpl-bezig");
  var avatar = bezigTpl.content.querySelector("img").getAttribute("src");
  var bezig = false;

  function bericht(rol, tekst) {
    var div = document.createElement("div");
    div.className = "bericht " + rol;
    if (rol === "ai") {
      var img = document.createElement("img");
      img.src = avatar; img.alt = ""; img.className = "avatar";
      div.appendChild(img);
    }
    var p = document.createElement("p");
    p.textContent = tekst;   // nooit innerHTML: tekst blijft tekst
    div.appendChild(p);
    gesprek.appendChild(div);
    div.scrollIntoView({ behavior: "smooth", block: "end" });
    return div;
  }

  function zetKnoppen(lijst) {
    knoppen.innerHTML = "";
    (lijst || []).forEach(function (k) {
      var b = document.createElement("button");
      b.type = "submit"; b.name = "antwoord"; b.value = k; b.className = "snel"; b.textContent = k;
      knoppen.appendChild(b);
    });
  }

  function stuur(tekst) {
    tekst = (tekst || "").trim();
    if (!tekst || bezig) return;
    bezig = true;
    form.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
    var eigen = bericht("klant", tekst);
    veld.value = "";
    knoppen.innerHTML = "";
    var wacht = bezigTpl.content.firstElementChild.cloneNode(true);
    gesprek.appendChild(wacht);
    wacht.scrollIntoView({ behavior: "smooth", block: "end" });
    var data = new FormData();
    data.append("antwoord", tekst);
    fetch(form.action, { method: "POST", body: data, headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        wacht.remove();
        if (!res.ok) { bericht("ai", res.j.fout || "Er ging iets mis."); eigen.remove(); veld.value = tekst; return; }
        if (res.j.klant && res.j.klant !== tekst) eigen.querySelector("p").textContent = res.j.klant;
        bericht("ai", res.j.vraag);
        zetKnoppen(res.j.knoppen);
        if (balk) balk.value = res.j.voortgang;
        if (res.j.volgende) { setTimeout(function () { window.location.href = res.j.volgende + (document.body.classList.contains("embed") ? "?embed=1" : ""); }, 1600); }
      })
      .catch(function () { wacht.remove(); form.submit(); })
      .finally(function () {
        bezig = false;
        form.querySelectorAll("button").forEach(function (b) { b.disabled = false; });
        veld.focus();
      });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var knop = e.submitter && e.submitter.name === "antwoord" ? e.submitter.value : veld.value;
    stuur(knop);
  });
  veld.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); stuur(veld.value); }
  });
  veld.addEventListener("input", function () { veld.style.height = "auto"; veld.style.height = Math.min(veld.scrollHeight, 160) + "px"; });
  var laatste = gesprek.lastElementChild;
  if (laatste) laatste.scrollIntoView({ block: "end" });
})();
