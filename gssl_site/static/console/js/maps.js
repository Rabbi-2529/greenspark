/* ==========================================================================
   The console's maps, on OpenStreetMap, drawn by Leaflet.

   Two kinds:

   * A map under the latitude and longitude on the client, survey and sale
     forms (inputs marked data-cns-map="lat" and "lng"): a dot where the
     numbers typed point, moving as they change, in the colour that kind of
     record has on the dashboard's map.
   * A map of many records (data-cns-livemap="<id of a JSON block>"): the
     clients, surveys or sales as coloured pins, each opening a short
     summary with its photograph and a link to the full record. Each entry
     in the JSON is one kind of record:
       {"name": "Clients", "kind": "clients",
        "points": [[lat, lng, title, [lines], photo address, record address]]}

   Only the tiles come from outside (tile.openstreetmap.org, allowed by the
   console's CSP). Nothing here writes a style attribute: Leaflet places
   things through the CSSOM, which the CSP allows, and the rest is classes.
   ========================================================================== */
(function () {
  "use strict";

  if (!window.L) return;   /* Leaflet did not load: the fields still work */

  var TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  var ATTRIBUTION =
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

  /* Where the programme works: what an empty map shows. */
  var HOME = [23.75, 90.0];
  var HOME_ZOOM = 7;
  var PIN_ZOOM = 15;

  /* The colours come from the stylesheet's tokens, so the pins match the
     panel in either mode. The fallbacks are the light mode's values. */
  function token(name, fallback) {
    var value = window.getComputedStyle(document.body).getPropertyValue(name);
    return (value && value.trim()) || fallback;
  }
  var COLOURS = {
    clients: token("--gs-leaf-700", "#157A3F"),
    surveys: token("--gs-prog-water", "#2C9AC7"),
    sales: token("--gs-prog-cookstove", "#E46A2E")
  };

  /* The dashboard's dot. A circle drawn by Leaflet, not its pin picture:
     that is a file Leaflet finds from its stylesheet by name, and the name
     changes when the stylesheet is collected for the live site. */
  function dot(at, colour) {
    return L.circleMarker(at, {
      radius: 7, color: "#FFFFFF", weight: 1.5, fillColor: colour, fillOpacity: 0.9
    });
  }

  function baseMap(element, options, onResize) {
    element.textContent = "";                /* the no-JavaScript line */
    var map = L.map(element, options);
    L.tileLayer(TILES, { maxZoom: 19, attribution: ATTRIBUTION }).addTo(map);
    /* A map drawn while its box was hidden -- a step of the form not open
       yet -- has no size. Redraw it once it is seen. */
    if (window.ResizeObserver) {
      var width = 0;
      new ResizeObserver(function () {
        var now = element.clientWidth;
        if (now === width) return;
        var wasHidden = width === 0;
        width = now;
        map.invalidateSize();
        if (wasHidden && onResize) onResize();
      }).observe(element);
    }
    return map;
  }

  /* ---- A map under the latitude and longitude ---------------------------- */

  function place(lat, lng) {
    var a = parseFloat(lat.value);
    var b = parseFloat(lng.value);
    if (!isFinite(a) || !isFinite(b)) return null;
    if (Math.abs(a) > 90 || Math.abs(b) > 180 || (a === 0 && b === 0)) return null;
    return [a, b];
  }

  function fieldMap(form) {
    var lat = form.querySelector('[data-cns-map="lat"]');
    var lng = form.querySelector('[data-cns-map="lng"]');
    if (!lat || !lng) return;

    /* Under whichever of the two comes second. */
    var later = lat.compareDocumentPosition(lng) & Node.DOCUMENT_POSITION_FOLLOWING ? lng : lat;
    var field = later.closest(".cns-field");
    if (!field) return;

    var holder = document.createElement("div");
    holder.className = "cns-field cns-field--wide cns-mapfield";
    var label = document.createElement("p");
    label.className = "cns-label";
    label.textContent = "On the map";
    var box = document.createElement("div");
    box.className = "cns-map cns-map--field";
    box.setAttribute("role", "img");
    box.setAttribute("aria-label", "Map of the latitude and longitude above");
    var note = document.createElement("p");
    note.className = "cns-help";
    holder.appendChild(label);
    holder.appendChild(box);
    holder.appendChild(note);
    field.insertAdjacentElement("afterend", holder);

    var colour = COLOURS[lat.getAttribute("data-cns-map-kind")] || COLOURS.clients;
    var map;
    var marker = null;
    function show() {
      var at = place(lat, lng);
      if (at) {
        if (marker) marker.setLatLng(at);
        else marker = dot(at, colour).addTo(map);
        map.setView(at, Math.max(map.getZoom() || 0, PIN_ZOOM));
        note.textContent = "On the map at " + at[0].toFixed(6) + ", " + at[1].toFixed(6) + ".";
      } else {
        if (marker) { map.removeLayer(marker); marker = null; }
        map.setView(HOME, HOME_ZOOM);
        note.textContent = lat.value || lng.value
          ? "That is not a place on the map: check the latitude and longitude."
          : "Type a latitude and longitude to see the place.";
      }
    }
    map = baseMap(box, { scrollWheelZoom: false }, show);

    var timer = null;
    function soon() {
      window.clearTimeout(timer);
      timer = window.setTimeout(show, 300);
    }
    lat.addEventListener("input", soon);
    lng.addEventListener("input", soon);
    show();
  }

  /* ---- A map of many records --------------------------------------------- */

  function summary(point) {
    var box = document.createElement("div");
    box.className = "cns-pin";
    if (point[4]) {
      var img = document.createElement("img");
      img.className = "cns-pin__img";
      img.src = point[4];
      img.alt = "";
      box.appendChild(img);
    }
    var title = document.createElement("p");
    title.className = "cns-pin__title";
    title.textContent = point[2];
    box.appendChild(title);
    (point[3] || []).forEach(function (text) {
      var line = document.createElement("p");
      line.className = "cns-pin__line";
      line.textContent = text;
      box.appendChild(line);
    });
    var more = document.createElement("a");
    more.className = "cns-btn cns-btn--primary cns-btn--sm cns-pin__more";
    more.href = point[5];
    more.textContent = "Read full details";
    box.appendChild(more);
    return box;
  }

  function key(layer) {
    /* The layer switch takes HTML: the swatch is a class, the words are
       escaped. */
    var words = document.createElement("span");
    words.textContent = layer.name + " (" + layer.points.length + ")";
    return '<span class="cns-map__key cns-map__key--' + layer.kind.replace(/[^a-z-]/g, "") +
      '" aria-hidden="true"></span>' + words.innerHTML;
  }

  function liveMap(element) {
    var source = document.getElementById(element.getAttribute("data-cns-livemap"));
    if (!source) return;
    var layers;
    try {
      layers = JSON.parse(source.textContent);
    } catch (error) {
      return;
    }
    var map = baseMap(element, {
      preferCanvas: true,      /* a few thousand pins draw fast on a canvas */
      scrollWheelZoom: element.hasAttribute("data-cns-wheel")
    });
    var bounds = L.latLngBounds([]);
    var overlays = {};
    layers.forEach(function (layer) {
      var colour = COLOURS[layer.kind] || COLOURS.clients;
      var group = L.featureGroup();
      layer.points.forEach(function (point) {
        dot([point[0], point[1]], colour)
          .bindPopup(function () { return summary(point); }, { minWidth: 220, maxWidth: 260 })
          .addTo(group);
        bounds.extend([point[0], point[1]]);
      });
      group.addTo(map);
      overlays[key(layer)] = group;
    });
    if (layers.length > 1) {
      L.control.layers(null, overlays, { collapsed: false }).addTo(map);
    }
    function frame() {
      if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: PIN_ZOOM });
      else map.setView(HOME, HOME_ZOOM);
    }
    frame();
  }

  function start() {
    document.querySelectorAll("form").forEach(fieldMap);
    document.querySelectorAll("[data-cns-livemap]").forEach(liveMap);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
