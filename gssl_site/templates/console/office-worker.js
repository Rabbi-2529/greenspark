{% autoescape off %}/* ==========================================================================
   Green Spark — office worker
   Keeps a copy of the new client, survey and sale forms, and of the files
   they load, so a field officer can open one with no signal, fill it in and
   save it as a draft on the device (drafts.js) to send later.

   - The forms come from the network first. On a weak signal the copy is
     shown after a few seconds instead, and the fresh one is kept when it
     arrives.
   - Files with a version in their name never change, so the copy is used.
   - Nothing else in the console is kept, and every copy is dropped when
     anyone signs in or out.
   ========================================================================== */
"use strict";

var KEPT = "gssl-office-1";
var PAGES = {{ pages }};
var SIGN_IN = {{ sign_in }};
var SIGN_OUT = {{ sign_out }};
var STATIC = {{ static }};
var VERSIONED = /\.[0-9a-f]{12}\.[a-z0-9]+$/;
var WAIT = 4000;

self.addEventListener("install", function () {
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (names) {
    return Promise.all(names.filter(function (name) {
      return name.indexOf("gssl-office") === 0 && name !== KEPT;
    }).map(function (name) {
      return caches.delete(name);
    }));
  }).then(function () {
    return self.clients.claim();
  }));
});

function worthKeeping(response) {
  return response && response.ok && response.type === "basic" && !response.redirected;
}

function kept(key) {
  return caches.open(KEPT).then(function (cache) {
    return cache.match(key, { ignoreSearch: true });
  });
}

/* The network's answer, or the copy if the network fails or, with a wait,
   takes longer than that. A fresh answer replaces the copy. */
function networkFirst(event, key, wait) {
  var network = fetch(event.request);
  event.waitUntil(network.then(function (response) {
    if (!worthKeeping(response)) return undefined;
    var copy = response.clone();
    return caches.open(KEPT).then(function (cache) {
      return cache.put(key, copy);
    });
  }).catch(function () {
    return undefined;
  }));

  event.respondWith(new Promise(function (resolve, reject) {
    var timer = wait ? setTimeout(function () {
      kept(key).then(function (copy) {
        if (copy) resolve(copy);
      });
    }, wait) : 0;
    network.then(function (response) {
      clearTimeout(timer);
      resolve(response);
    }, function (error) {
      clearTimeout(timer);
      kept(key).then(function (copy) {
        if (copy) resolve(copy);
        else reject(error);
      });
    });
  }));
}

function copyFirst(event) {
  event.respondWith(kept(event.request).then(function (copy) {
    if (copy) return copy;
    return fetch(event.request).then(function (response) {
      if (worthKeeping(response)) {
        var stored = response.clone();
        caches.open(KEPT).then(function (cache) {
          cache.put(event.request, stored);
        });
      }
      return response;
    });
  }));
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  var url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate" && (url.pathname === SIGN_IN || url.pathname === SIGN_OUT)) {
    event.waitUntil(caches.delete(KEPT));
    return;
  }
  if (request.method !== "GET") return;

  if (request.mode === "navigate" && PAGES.indexOf(url.pathname) !== -1) {
    networkFirst(event, url.pathname, WAIT);
  } else if (url.pathname.indexOf(STATIC) === 0) {
    if (VERSIONED.test(url.pathname)) copyFirst(event);
    else networkFirst(event, request, 0);
  }
});
{% endautoescape %}