/* ==========================================================================
   Home video hero ([data-vhero]). Classic script, CSP-safe (CSSOM only).
   - Wide (16:9) or tall (9:16) cut chosen by screen shape, swapped on rotate.
   - One file per visitor from the list the page carries (#hero-video, set in
     the console): sized to the screen, stepped down on slow connections, and
     AV1 or H.264 by what the device decodes smoothly (MediaCapabilities).
   - Poster paints first (LCP); footage loads after the page has loaded.
   - prefers-reduced-motion, Save-Data or 2G: poster only, the play button still works.
   - Pauses off screen and in background tabs; pause/play button (WCAG 2.2.2).
   ========================================================================== */
(function (w, d, GS) {
  "use strict";

  GS.register("videoHero", function (ctx) {
    GS.qsa("[data-vhero]", ctx).forEach(function (hero) {
      if (hero._gs) return; hero._gs = true;
      var video = GS.qs("video", hero), btn = GS.qs(".gs-vhero__toggle", hero);
      if (!video || !btn) return;
      var data = d.getElementById(video.getAttribute("data-sources") || "");
      var ladder; try { ladder = JSON.parse(data.textContent); } catch (e) { return; }
      var tallMQ = w.matchMedia("(max-aspect-ratio: 4/5)");
      var conn = navigator.connection || {};
      var coarse = w.matchMedia("(pointer: coarse)").matches;
      var userPaused = GS.reducedMotion() || GS.saveData() || /(^|-)2g$/.test(conn.effectiveType || "");
      var inView = true, ready = false, current = null, picking = null;

      // Title words rise in one by one (stagger set through CSSOM, not inline HTML)
      GS.qsa(".gs-vhero__title", hero).forEach(function (title) {
        if (title._split) return; title._split = true;
        var words = title.textContent.trim().split(/\s+/);
        title.textContent = "";
        words.forEach(function (word, i) {
          var outer = d.createElement("span"), inner = d.createElement("span");
          outer.className = "w"; inner.textContent = word; inner.style.setProperty("--i", i);
          outer.appendChild(inner); title.appendChild(outer);
          if (i < words.length - 1) title.appendChild(d.createTextNode(" "));
        });
      });

      // Smallest size that still fills the screen; one smaller on 3G.
      function rungIndex(shape) {
        var rungs = ladder[shape], dpr = Math.min(w.devicePixelRatio || 1, 2);
        var vw = w.innerWidth * dpr, vh = w.innerHeight * dpr;
        var need = shape === "wide" ? Math.max(vw, vh * 16 / 9) : Math.max(vh, vw * 16 / 9);
        var i = 0;
        while (i < rungs.length - 1 && (shape === "wide" ? rungs[i + 1].w : rungs[i + 1].h) >= need * 0.9) i++;
        if (conn.effectiveType === "3g") i = Math.min(i + 1, rungs.length - 1);
        return i;
      }
      // Phones: what they decode in hardware first; computers: the smallest file that plays smoothly.
      function codecIndex(r) {
        var mc = navigator.mediaCapabilities, k;
        if (r.files.length < 2) return Promise.resolve(0);
        if (!mc || !mc.decodingInfo) {
          for (k = 0; k < r.files.length; k++) if (video.canPlayType(r.files[k].type) === "probably") return Promise.resolve(k);
          return Promise.resolve(r.files.length - 1);
        }
        return Promise.all(r.files.map(function (f) {
          return mc.decodingInfo({ type: "file", video: { contentType: f.type, width: r.w, height: r.h, bitrate: f.bitrate, framerate: 30 } })
            .then(function (info) { return info; }, function () { return { supported: false }; });
        })).then(function (infos) {
          var tests = coarse ? [function (i) { return i.supported && i.smooth && i.powerEfficient; }, function (i) { return i.supported && i.smooth; }]
                             : [function (i) { return i.supported && i.smooth; }];
          tests.push(function (i) { return i.supported; });
          for (var t = 0; t < tests.length; t++) for (k = 0; k < infos.length; k++) if (tests[t](infos[k])) return k;
          return r.files.length - 1;
        });
      }
      function load(shape) {
        if (picking && picking.shape === shape) return picking.p;
        var rungs = ladder[shape], i = rungIndex(shape);
        var p = codecIndex(rungs[i]).then(function (k) {
          var f = rungs[i].files[k];
          if (conn.downlink && f.bitrate && conn.downlink * 1e6 < f.bitrate * 0.8 && i < rungs.length - 1) {
            i++; f = rungs[i].files[Math.min(k, rungs[i].files.length - 1)];
          }
          if (current === f.src) return;
          var t = video.currentTime || 0;
          current = f.src;
          video.preload = "auto";
          video.src = f.src;
          if (t) video.addEventListener("loadedmetadata", function once() { video.currentTime = t; video.removeEventListener("loadedmetadata", once); });
        });
        picking = { shape: shape, p: p };
        return p;
      }
      function ui() {
        btn.hidden = false;
        btn.setAttribute("aria-pressed", String(userPaused));
        btn.setAttribute("aria-label", userPaused ? "Play background video" : "Pause background video");
      }
      function sync() {
        if (!ready) return;
        if (!userPaused && inView && !d.hidden) {
          load(tallMQ.matches ? "tall" : "wide").then(function () {
            if (userPaused || !inView || d.hidden) return;
            var p = video.play();
            if (p && p.catch) p.catch(function () { userPaused = true; ui(); });   // autoplay blocked (e.g. iOS Low Power)
          });
        } else if (!video.paused) video.pause();
        ui();
      }

      video.addEventListener("playing", function () { video.classList.add("is-playing"); });
      btn.addEventListener("click", function () { userPaused = !userPaused; sync(); });
      var onShape = function () { picking = null; if (current) sync(); };
      if (tallMQ.addEventListener) tallMQ.addEventListener("change", onShape); else if (tallMQ.addListener) tallMQ.addListener(onShape);
      d.addEventListener("visibilitychange", sync);
      if ("IntersectionObserver" in w) {
        new IntersectionObserver(function (e) { inView = e[0].isIntersecting; sync(); }, { threshold: 0.05 }).observe(hero);
      }
      requestAnimationFrame(function () { hero.classList.add("is-loaded"); });
      // Fetch the video only once the page itself has loaded and the poster has faded up.
      var t0 = Date.now();
      var go = function () { setTimeout(function () { ready = true; sync(); }, Math.max(0, (GS.reducedMotion() ? 0 : 800) - (Date.now() - t0))); };
      if (d.readyState === "complete") go(); else w.addEventListener("load", go, { once: true });
    });
  });
})(window, document, window.GS);
