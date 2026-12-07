/* ==========================================================================
   Media: looping programme animations, the Meet GSSL video modal and the
   pointer tilt on collage cards. Classic script, CSP-safe.
   - video[data-loop-video]: muted, looping, decorative. Plays only while on
     screen and only when motion is allowed; otherwise the poster frame shows.
   - [data-video-modal]: plays its video when the modal opens, pauses on close.
   - video[data-site-video]: Meet GSSL and Solar MRV. Picks the portrait cut on
     portrait phones, 720p on small screens, Save-Data or 2G, 1080p otherwise,
     with the matching poster and captions; re-picks on rotation while paused.
   - [data-tilt]: card leans towards the pointer (fine pointers only).
   ========================================================================== */
(function (w, d, GS) {
  "use strict";

  function tryPlay(v) {
    if (v.preload !== "auto") { v.preload = "auto"; }
    var p = v.play(); if (p && p.catch) p.catch(function () { /* autoplay refused: poster stays */ });
  }

  GS.register("loopVideo", function (ctx) {
    var vids = GS.qsa("video[data-loop-video]", ctx).filter(function (v) { return !v._gs; });
    if (!vids.length) return;
    vids.forEach(function (v) { v._gs = true; v.muted = true; });
    if (GS.reducedMotion() || GS.saveData()) return;               // keep the still poster
    if (!("IntersectionObserver" in w)) { vids.forEach(tryPlay); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var v = en.target;
        if (en.isIntersecting) tryPlay(v); else if (!v.paused) v.pause();
      });
    }, { rootMargin: "120px 0px" });
    vids.forEach(function (v) { io.observe(v); });
  });

  GS.register("siteVideo", function (ctx) {
    var c = navigator.connection || {};
    var portraitMQ = w.matchMedia("(orientation: portrait) and (max-width: 820px)");
    GS.qsa("video[data-site-video]", ctx).forEach(function (v) {
      if (v._gsp) return; v._gsp = true;
      var a = function (n) { return v.getAttribute("data-" + n) || ""; };
      var track = GS.qs("track", v);
      function pick() {
        var px = Math.max(w.screen.width, w.screen.height) * (w.devicePixelRatio || 1);
        var small = c.saveData || /(^|-)2g$/.test(c.effectiveType || "") || px < 1500;
        var tall = portraitMQ.matches && a("mob-1080") !== a("web-1080");
        var src = tall ? a(small ? "mob-720" : "mob-1080") : a(small ? "web-720" : "web-1080");
        v.poster = a(tall ? "poster-mobile" : "poster-web");
        v.classList.toggle("is-portrait", tall);
        if (track && a("captions-web")) track.src = a(tall ? "captions-mobile" : "captions-web");
        if (src && v.getAttribute("src") !== src) v.setAttribute("src", src);
      }
      pick();
      var onTurn = function () { if (v.paused) pick(); };
      if (portraitMQ.addEventListener) portraitMQ.addEventListener("change", onTurn); else if (portraitMQ.addListener) portraitMQ.addListener(onTurn);
    });
  });

  // "Watch the video": bring the whole player into view under the header and
  // start it. play() runs inside the click, so the browser allows sound.
  GS.register("playVideoLink", function (ctx) {
    GS.qsa("a[data-play-video]", ctx).forEach(function (a) {
      if (a._gsp) return; a._gsp = true;
      a.addEventListener("click", function (e) {
        var box = d.querySelector(a.getAttribute("href")); if (!box) return;
        var v = box.tagName === "VIDEO" ? box : GS.qs("video", box); if (!v) return;
        e.preventDefault();
        var shift = 0;
        try { shift = new DOMMatrixReadOnly(w.getComputedStyle(box).transform).m42 || 0; } catch (err) {}
        box.classList.add("is-revealed");
        var head = parseFloat(w.getComputedStyle(d.documentElement).getPropertyValue("--gs-header-h")) || 80;
        var r = v.getBoundingClientRect(), room = w.innerHeight - head;
        var top = w.scrollY + r.top - shift - head - Math.max(12, (room - r.height) / 2);
        w.scrollTo({ top: Math.max(0, top), behavior: GS.reducedMotion() ? "auto" : "smooth" });
        v.preload = "auto";
        var p = v.play(); if (p && p.catch) p.catch(function () {});
      });
    });
  });

  GS.register("videoModal", function (ctx) {
    GS.qsa("[data-video-modal]", d).forEach(function (m) {
      if (m._gsv) return; m._gsv = true;
      var v = GS.qs("video", m); if (!v) return;
      new MutationObserver(function () {
        if (m.classList.contains("is-open")) { v.preload = "auto"; var p = v.play(); if (p && p.catch) p.catch(function () {}); }
        else if (!v.paused) v.pause();
      }).observe(m, { attributes: true, attributeFilter: ["class"] });
    });
  });

  GS.register("tilt", function (ctx) {
    if (GS.reducedMotion() || !w.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    GS.qsa("[data-tilt]", ctx).forEach(function (el) {
      if (el._gst) return; el._gst = true;
      el.addEventListener("pointermove", function (e) {
        var r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        el.style.setProperty("--rx", (x * 7).toFixed(2) + "deg");
        el.style.setProperty("--ry", (-y * 7).toFixed(2) + "deg");
      });
      el.addEventListener("pointerleave", function () { el.style.setProperty("--rx", "0deg"); el.style.setProperty("--ry", "0deg"); });
    });
  });
})(window, document, window.GS);
