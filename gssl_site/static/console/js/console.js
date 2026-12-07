/* ==========================================================================
   Green Spark — website console
   Progressive enhancement only. Every screen works with JavaScript off: the
   filters have an Apply button (hidden once they apply themselves),
   ordering falls back to the sort field on the form, a stepped form shows
   all its sections at once, and nothing here is required to save a change.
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

      /* A photo album of three stops at three: the add button goes once
         the rows reach the formset's MAX_NUM_FORMS. */
      var max = document.querySelector('input[name="' + prefix + '-MAX_NUM_FORMS"]');
      var limit = max ? parseInt(max.value, 10) || 0 : 0;
      var holderP = button.closest(".cns-inlines__add") || button;
      function atLimit() {
        return limit > 0 && (parseInt(total.value, 10) || 0) >= limit;
      }
      holderP.hidden = atLimit();

      button.addEventListener("click", function () {
        if (atLimit()) return;
        var index = parseInt(total.value, 10) || 0;
        var markup = template.innerHTML.split("__prefix__").join(String(index));
        var holder = document.createElement("div");
        holder.innerHTML = markup;
        var row = holder.firstElementChild;
        if (!row) return;

        group.appendChild(row);
        total.value = String(index + 1);
        renumber(group);
        holderP.hidden = atLimit();

        /* Select2 and the rich-text editor attach on load; tell them. */
        document.dispatchEvent(
          new CustomEvent("cns:rowadded", { detail: { row: row } })
        );
        var first = row.querySelector("input, select, textarea");
        if (first) first.focus();
      });
    });
  }

  /* ---- Upload boxes -------------------------------------------------------
     The file input already covers the box, so clicking and dropping work
     without this. It names the file picked and shows a photograph before it
     is sent -- the browser's own copy (a blob: address), nothing uploaded
     yet -- and lights the box while a file is dragged over it. */

  function wireDrop(root) {
    (root || document).querySelectorAll("[data-cns-drop]").forEach(function (box) {
      if (box.getAttribute("data-cns-drop-ready")) return;
      box.setAttribute("data-cns-drop-ready", "1");
      var zone = box.querySelector(".cns-drop__zone");
      var input = box.querySelector('input[type="file"]');
      var name = box.querySelector("[data-cns-drop-name]");
      var preview = box.querySelector("[data-cns-drop-preview]");
      if (!zone || !input) return;
      ["dragenter", "dragover"].forEach(function (type) {
        input.addEventListener(type, function () { zone.classList.add("is-over"); });
      });
      ["dragleave", "drop"].forEach(function (type) {
        input.addEventListener(type, function () { zone.classList.remove("is-over"); });
      });
      input.addEventListener("change", function () {
        var file = input.files && input.files[0];
        if (name) {
          name.textContent = file ? file.name : "";
          name.hidden = !file;
        }
        if (preview) {
          if (preview.src) URL.revokeObjectURL(preview.src);
          if (file && /^image\//.test(file.type)) {
            preview.src = URL.createObjectURL(file);
            preview.hidden = false;
          } else {
            preview.removeAttribute("src");
            preview.hidden = true;
          }
        }
      });
    });
  }

  /* ---- Lists that narrow each other --------------------------------------
     Pick a division and the district list offers only its districts; pick
     a district and the upazilas follow. The server marks each option with
     its parent (data-parent) and each narrowed list with the field it
     follows (data-cns-parent). Without this every option is offered and the
     form checks the pairing when it is saved.

     Select2 announces its changes through jQuery, which a plain
     addEventListener never hears, so the listening and the telling go
     through jQuery when it is on the page. */

  function onChange(el, handler) {
    if (window.jQuery) window.jQuery(el).on("change", handler);
    else el.addEventListener("change", handler);
  }

  function announce(el) {
    if (window.jQuery) window.jQuery(el).trigger("change");
    else el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function wireNarrowing() {
    document.querySelectorAll("select[data-cns-parent]").forEach(function (child) {
      var form = child.form;
      var parent = form && form.elements[child.getAttribute("data-cns-parent")];
      if (!parent || !parent.tagName || parent.tagName !== "SELECT") return;
      // The list's own pieces, in order: options, and groups of options
      // (unions under their upazila). A group is put back only if one of
      // its options is, so a narrowed list keeps its headings.
      var parts = Array.prototype.slice.call(child.children).map(function (part) {
        return {
          node: part,
          options: part.tagName === "OPTGROUP" ? Array.prototype.slice.call(part.children) : null
        };
      });

      function narrow(tell) {
        var chosen = parent.value;
        var keep = child.value;
        function fits(option) {
          var owner = option.getAttribute("data-parent");
          return !option.value || !chosen || !owner || owner === chosen;
        }
        while (child.firstChild) child.removeChild(child.firstChild);
        parts.forEach(function (part) {
          if (!part.options) {
            if (fits(part.node)) child.appendChild(part.node);
            return;
          }
          while (part.node.firstChild) part.node.removeChild(part.node.firstChild);
          var kept = part.options.filter(fits);
          kept.forEach(function (option) { part.node.appendChild(option); });
          if (kept.length) child.appendChild(part.node);
        });
        var still = Array.prototype.some.call(child.options, function (option) {
          return option.value === keep;
        });
        child.value = still ? keep : "";
        if (tell && child.value !== keep) announce(child);
      }

      narrow(false);
      onChange(parent, function () { narrow(true); });
    });
  }

  /* ---- A long form, one step at a time -----------------------------------
     A record's form runs to thirty fields in seven sections. Green Spark
     asked for it as steps: one section on the screen, Back and Next, a bar
     that says how far along you are, and Create on the last step. Next
     checks the section it is leaving, so a missing name is found on the
     step it belongs to rather than after the last one.

     Any step can be opened from the list at the top -- editing a record is
     usually one change in one section, and walking through six to reach it
     would be a chore. After a save that failed, the form opens on the first
     step with a problem in it.

     Without JavaScript every section is shown, one after another, and the
     form saves the same way. */

  function wireSteps() {
    var form = document.querySelector("form[data-cns-steps]");
    if (!form) return;
    var steps = Array.prototype.slice.call(form.querySelectorAll("[data-cns-step]"));
    if (steps.length < 2) return;

    var nav = form.querySelector("[data-cns-stepnav]");
    var count = form.querySelector("[data-cns-step-count]");
    var name = form.querySelector("[data-cns-step-name]");
    var bar = form.querySelector("[data-cns-step-bar]");
    var items = Array.prototype.slice.call(form.querySelectorAll("[data-cns-goto]"));
    var back = form.querySelector("[data-cns-back]");
    var next = form.querySelector("[data-cns-next]");
    var creating = form.hasAttribute("data-creating");
    var last = steps.length - 1;
    var current = 0;

    form.classList.add("is-stepped");
    [nav, back, next].forEach(function (el) { if (el) el.hidden = false; });

    function fieldsOf(step) {
      return Array.prototype.slice.call(step.querySelectorAll("input, select, textarea"));
    }

    function firstProblem(index) {
      var fields = fieldsOf(steps[index]);
      for (var i = 0; i < fields.length; i += 1) {
        var field = fields[i];
        if (field.disabled || !field.willValidate) continue;
        if (!field.checkValidity()) return field;
      }
      return null;
    }

    function show(index, move) {
      current = Math.max(0, Math.min(last, index));
      steps.forEach(function (step, i) { step.hidden = i !== current; });
      if (count) count.textContent = "Step " + (current + 1) + " of " + steps.length;
      if (name) name.textContent = steps[current].getAttribute("data-cns-step");
      if (bar) { bar.max = steps.length; bar.value = current + 1; }
      items.forEach(function (item, i) {
        if (i === current) item.setAttribute("aria-current", "step");
        else item.removeAttribute("aria-current");
        item.classList.toggle("is-done", i < current);
      });
      if (back) back.hidden = current === 0;
      if (next) next.hidden = current === last;
      form.classList.toggle("is-last-step", current === last);
      if (move && nav) {
        nav.scrollIntoView({ block: "start", behavior: "smooth" });
        var first = fieldsOf(steps[current]).filter(function (field) {
          return field.type !== "hidden" && !field.disabled;
        })[0];
        if (first) first.focus({ preventScroll: true });
      }
    }

    function goTo(index) {
      if (creating && index > current) {
        for (var i = current; i < index; i += 1) {
          var problem = firstProblem(i);
          if (problem) {
            if (i !== current) show(i, true);
            problem.reportValidity();
            return;
          }
        }
      }
      show(index, true);
    }

    if (next) next.addEventListener("click", function () { goTo(current + 1); });
    if (back) back.addEventListener("click", function () { show(current - 1, true); });
    items.forEach(function (item, i) {
      item.addEventListener("click", function () { goTo(i); });
    });

    /* Enter in a box moves on rather than creating a half-filled record. */
    form.addEventListener("keydown", function (event) {
      var target = event.target;
      if (event.key !== "Enter" || !creating || current === last) return;
      if (!target || target.tagName === "TEXTAREA" || target.tagName === "BUTTON") return;
      event.preventDefault();
      goTo(current + 1);
    });

    var start = 0;
    for (var i = 0; i < steps.length; i += 1) {
      if (steps[i].querySelector(".has-error, .cns-errors")) { start = i; break; }
    }
    show(start, false);
  }

  /* ---- Light or dark ------------------------------------------------------

     The server has already put the choice on the body from a cookie, so the
     page never loads in the wrong one and flips. This only handles the
     switch: flip the attribute now, so it is instant, and write the cookie
     so the next page arrives right.

     With no choice yet the panel is light, so the first press goes dark.
  -------------------------------------------------------------------------- */

  function currentTheme() {
    var chosen = document.body.getAttribute("data-cns-theme");
    return chosen === "dark" ? "dark" : "light";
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
    wireDrop();
    document.addEventListener("cns:rowadded", function (event) {
      wireDrop(event.detail && event.detail.row);
    });
    wireNarrowing();
    wireSteps();
    wireThemeSwitch();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
