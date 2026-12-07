/* ==========================================================================
   Green Spark — website console
   Progressive enhancement only. Every screen works with JavaScript off: the
   filters have an Apply button (hidden once they apply themselves),
   ordering falls back to the sort field on the form, and nothing here is
   required to save a change.
   No inline scripts and no inline styles: the console runs under the site's
   own Content-Security-Policy.
   ========================================================================== */
(function () {
  "use strict";

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && meta.content) return meta.content;
    var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : "";
  }

  /* ---- Filters submit themselves ---------------------------------------- */

  function wireAutoSubmit() {
    document.querySelectorAll("select[data-autosubmit]").forEach(function (select) {
      select.addEventListener("change", function () {
        var form = select.closest("form");
        if (form) form.requestSubmit ? form.requestSubmit() : form.submit();
      });
    });
  }

  /* ---- A list filters as you type ---------------------------------------
     Every keystroke in the search (after a short pause) and every change to
     a filter fetches the same page with the new query and swaps in its
     results, so there is no Apply to press. The address bar follows, so
     the filtered list can be bookmarked or sent, and the export link
     exports what is on the screen.

     If the fetch fails the form is submitted the ordinary way, which is
     also what happens with JavaScript off. From a file on disk there is no
     server to ask, so nothing happens at all. */

  function liveQuery(form) {
    var params = new URLSearchParams();
    new FormData(form).forEach(function (value, key) {
      if (typeof value === "string" && value.trim() !== "") params.append(key, value.trim());
    });
    return params.toString();
  }

  function wireLiveFilters() {
    var form = document.querySelector("form[data-cns-live]");
    var results = document.querySelector("[data-cns-results]");
    if (!form || !results || !window.fetch || !window.DOMParser || !window.URLSearchParams) return;

    var clear = form.querySelector("[data-cns-clear]");
    var exportLink = document.querySelector("[data-cns-export]");
    var timer = null;
    var latest = 0;
    form.classList.add("is-live");

    function run() {
      window.clearTimeout(timer);
      var query = liveQuery(form);
      var url = window.location.pathname + (query ? "?" + query : "");
      var mine = ++latest;
      if (window.location.protocol === "file:") return;
      results.setAttribute("aria-busy", "true");

      fetch(url, {
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" }
      }).then(function (response) {
        if (!response.ok) throw new Error(String(response.status));
        return response.text();
      }).then(function (html) {
        if (mine !== latest) return;          /* a newer one is on its way */
        var fresh = new DOMParser().parseFromString(html, "text/html")
          .querySelector("[data-cns-results]");
        if (!fresh) throw new Error("no results in the page");
        results.innerHTML = fresh.innerHTML;
        results.removeAttribute("aria-busy");
        window.history.replaceState(null, "", url);
        if (exportLink) {
          exportLink.href = exportLink.getAttribute("data-cns-export") + (query ? "?" + query : "");
        }
        if (clear) clear.hidden = !query.replace(/(^|&)(sort|dir)=[^&]*/g, "");
        wireReorder();
      }).catch(function () {
        if (mine === latest) form.submit();
      });
    }

    form.addEventListener("input", function (event) {
      if (event.target.matches("input[type=search], input[type=text]")) {
        window.clearTimeout(timer);
        timer = window.setTimeout(run, 250);
      }
    });
    form.addEventListener("change", function (event) {
      if (event.target.matches("select, input[type=date]")) run();
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      run();
    });
  }

  /* ---- Warn before leaving an edited form ------------------------------- */

  function wireUnsavedGuard() {
    document.querySelectorAll("form[data-guard]").forEach(function (form) {
      var dirty = false;
      var saving = false;

      form.addEventListener("input", function () { dirty = true; });
      form.addEventListener("change", function () { dirty = true; });
      form.addEventListener("submit", function () { saving = true; });

      window.addEventListener("beforeunload", function (event) {
        if (!dirty || saving) return undefined;
        event.preventDefault();
        // Browsers show their own wording; the value only has to be set.
        event.returnValue = "";
        return "";
      });
    });
  }

  /* ---- Drag to reorder --------------------------------------------------- */

  function rowsOf(body) {
    return Array.prototype.slice.call(body.querySelectorAll("tr[data-pk]"));
  }

  function saveOrder(body) {
    var url = body.getAttribute("data-reorder-url");
    if (!url) return;
    var ids = rowsOf(body).map(function (row) { return row.getAttribute("data-pk"); });

    fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "X-Requested-With": "XMLHttpRequest"
      },
      body: JSON.stringify({ ids: ids }),
      credentials: "same-origin"
    }).then(function (response) {
      body.classList.toggle("is-saved", response.ok);
      if (!response.ok) window.location.reload();
    }).catch(function () {
      window.location.reload();
    });
  }

  function wireReorder() {
    document.querySelectorAll("tbody[data-sortable]").forEach(function (body) {
      var dragging = null;

      if (body.getAttribute("data-wired")) return;
      body.setAttribute("data-wired", "1");
      rowsOf(body).forEach(function (row) {
        var handle = row.querySelector(".cns-drag");
        if (!handle) return;

        // Only the handle starts a drag, so selecting text in a cell still works.
        handle.setAttribute("draggable", "true");

        handle.addEventListener("dragstart", function (event) {
          dragging = row;
          row.classList.add("is-dragging");
          if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", row.getAttribute("data-pk"));
          }
        });

        handle.addEventListener("dragend", function () {
          row.classList.remove("is-dragging");
          if (dragging) saveOrder(body);
          dragging = null;
        });

        row.addEventListener("dragover", function (event) {
          if (!dragging || dragging === row) return;
          event.preventDefault();
          var box = row.getBoundingClientRect();
          var below = event.clientY > box.top + box.height / 2;
          body.insertBefore(dragging, below ? row.nextSibling : row);
        });
      });
    });
  }


  /* ---- Another row on an inline ------------------------------------------
     Django gives every formset an empty_form with __prefix__ where the
     number goes. Cloning it and counting TOTAL_FORMS up is all "add
     another" is. Without it, a tenth photograph means saving the album
     nine times.

     With JavaScript off the form still works: the server always renders one
     blank row, so a row can still be added, one save at a time. */

  function renumber(group) {
    var n = 0;
    group.querySelectorAll("[data-inline-row]").forEach(function (row) {
      n += 1;
      var badge = row.querySelector("[data-inline-number]");
      if (badge) badge.textContent = String(n);
    });
  }

  function wireInlineAdd() {
    document.querySelectorAll("[data-inline-add]").forEach(function (button) {
      var prefix = button.getAttribute("data-inline-add");
      var group = document.querySelector('[data-prefix="' + prefix + '"]');
      var template = document.querySelector(
        '[data-inline-template="' + prefix + '"]'
      );
      var total = document.querySelector('input[name="' + prefix + '-TOTAL_FORMS"]');
      if (!group || !template || !total) {
        button.hidden = true;        /* nothing to clone: do not pretend */
        return;
      }

      button.addEventListener("click", function () {
        var index = parseInt(total.value, 10) || 0;
        var markup = template.innerHTML.split("__prefix__").join(String(index));
        var holder = document.createElement("div");
        holder.innerHTML = markup;
        var row = holder.firstElementChild;
        if (!row) return;

        group.appendChild(row);
        total.value = String(index + 1);
        renumber(group);

        /* Select2 and the rich-text editor attach on load; tell them. */
        document.dispatchEvent(
          new CustomEvent("cns:rowadded", { detail: { row: row } })
        );
        var first = row.querySelector("input, select, textarea");
        if (first) first.focus();
      });
    });
  }

  /* ---- Light or dark ------------------------------------------------------

     The server has already put the choice on the body from a cookie, so the
     page never loads in the wrong one and flips. This only handles the
     switch: flip the attribute now, so it is instant, and write the cookie
     so the next page arrives right.

     With no choice yet the CSS is following the operating system, so the
     first press has to flip away from whatever that currently is -- which is
     what matchMedia answers.
  -------------------------------------------------------------------------- */

  function currentTheme() {
    var chosen = document.body.getAttribute("data-cns-theme");
    if (chosen === "light" || chosen === "dark") return chosen;
    return window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark" : "light";
  }

  function wireThemeSwitch() {
    var buttons = document.querySelectorAll("[data-cns-theme-switch]");
    if (!buttons.length) return;

    Array.prototype.forEach.call(buttons, function (button) {
      button.addEventListener("click", function () {
        var next = currentTheme() === "dark" ? "light" : "dark";
        document.body.setAttribute("data-cns-theme", next);
        Array.prototype.forEach.call(buttons, function (other) {
          other.setAttribute("aria-pressed", next === "dark" ? "true" : "false");
        });
        /* A year, this path only, and not sent across sites: it is a
           preference, and nothing reads it but the panel. */
        document.cookie =
          "cns-theme=" + next + ";path=/;max-age=31536000;samesite=Lax";
      });
    });
  }

  /* ---- Go ---------------------------------------------------------------- */

  function start() {
    wireAutoSubmit();
    wireLiveFilters();
    wireUnsavedGuard();
    wireReorder();
    wireInlineAdd();
    wireThemeSwitch();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
