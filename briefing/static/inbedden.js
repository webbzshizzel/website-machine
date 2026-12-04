/* Zet de Site2go-briefing in een pagina van site2go.be, met automatische hoogte.
   Gebruik in WordPress (blok "Aangepaste HTML"):
     <div id="site2go-briefing" data-app="https://app.site2go.be" data-taal="nl"></div>
     <script src="https://app.site2go.be/briefing/static/inbedden.js" defer></script>      */
(function () {
  "use strict";
  var plek = document.getElementById("site2go-briefing");
  if (!plek) return;
  var app = (plek.getAttribute("data-app") || "").replace(/\/$/, "");
  var taal = plek.getAttribute("data-taal") === "fr" ? "fr" : "nl";
  var frame = document.createElement("iframe");
  frame.src = app + "/briefing/?embed=1&taal=" + taal;
  frame.title = taal === "fr" ? "Briefing Site2go" : "Site2go-briefing";
  frame.setAttribute("referrerpolicy", "no-referrer");
  frame.style.cssText = "width:100%;border:0;min-height:640px;display:block";
  plek.appendChild(frame);
  window.addEventListener("message", function (e) {
    if (e.origin !== new URL(app).origin || !e.data || e.data.site2go !== "hoogte") return;
    frame.style.height = Math.max(640, Number(e.data.hoogte) + 20) + "px";
  });
})();
