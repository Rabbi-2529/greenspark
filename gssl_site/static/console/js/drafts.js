/* ==========================================================================
   Green Spark — drafts on the device
   A new client, survey or sale can be saved as a draft and sent later, for
   field officers where the signal comes and goes.

   - "Save as draft" keeps the form, photographs and signed form included,
     in the device's own storage. Create does the same when there is no
     signal, instead of failing.
   - Create also keeps a copy just before it sends, so a form lost on a weak
     signal is still here. The page after a good save names the draft that
     arrived (data-sent) and its copy is dropped.
   - Each form carries a random key, and the server saves a key only once:
     a draft sent again, after an answer that never came back, is not saved
     twice.
   - The form lists its own drafts, with Open and Delete; every other
     screen says how many are waiting. Open fills the form in again: check
     it and press Create.
   - office-worker.js keeps a copy of these forms, so they open with no
     signal too.

   A draft belongs to the account that saved it; another account signed in
   on the same device does not see it. Without JavaScript or the storage,
   the forms work as they always did.
   ========================================================================== */
(function () {
  "use strict";

  var holder = document.querySelector("[data-cns-kept]");
  if (!holder) return;

  if ("serviceWorker" in navigator && location.protocol !== "file:") {
    navigator.serviceWorker.register(holder.getAttribute("data-worker")).catch(function () {});
  }
  if (!window.indexedDB || !window.Promise) return;

  var user = holder.getAttribute("data-user");
  var keyField = document.querySelector("input[name=cns_draft]");
  var form = keyField ? keyField.form : null;
  var kind = keyField ? keyField.getAttribute("data-kind") : "";
  var notice = document.createElement("div");
  var listing = document.createElement("div");
  holder.appendChild(notice);
  holder.appendChild(listing);

  /* ---- Storage ----------------------------------------------------------- */

  var opened = null;

  function database() {
    if (!opened) {
      opened = new Promise(function (resolve, reject) {
        var request = indexedDB.open("gssl-office", 1);
        request.onupgradeneeded = function () {
          request.result.createObjectStore("drafts", { keyPath: "key" });
        };
        request.onsuccess = function () { resolve(request.result); };
        request.onerror = function () { reject(request.error); };
      });
    }
    return opened;
  }

  /* Resolves once the change is written, not just asked for: the page may
     be about to send the form and go. */
  function write(change) {
    return database().then(function (db) {
      return new Promise(function (resolve, reject) {
        var transaction = db.transaction("drafts", "readwrite");
        change(transaction.objectStore("drafts"));
        transaction.oncomplete = function () { resolve(); };
        transaction.onerror = transaction.onabort = function () { reject(transaction.error); };
      });
    });
  }

  function mine() {
    return database().then(function (db) {
      return new Promise(function (resolve, reject) {
        var request = db.transaction("drafts").objectStore("drafts").getAll();
        request.onsuccess = function () {
          resolve(request.result.filter(function (draft) {
            return draft.user === user;
          }).sort(function (a, b) {
            return b.saved - a.saved;
          }));
        };
        request.onerror = function () { reject(request.error); };
      });
    });
  }

  /* ---- The form ---------------------------------------------------------- */

  function newKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    var bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    return Array.prototype.map.call(bytes, function (byte) {
      return ("0" + byte.toString(16)).slice(-2);
    }).join("");
  }

  function titleOf() {
    var field = form.elements.namedItem(keyField.getAttribute("data-title"));
    if (!field || !field.tagName) return "";
    if (field.tagName === "SELECT") {
      var option = field.options[field.selectedIndex];
      return option && option.value ? option.text.trim() : "";
    }
    return field.value.trim();
  }

  function keep() {
    var fields = [];
    var files = [];
    new FormData(form).forEach(function (value, name) {
      if (name === "csrfmiddlewaretoken" || name === keyField.name) return;
      if (typeof value === "string") fields.push([name, value]);
      else if (value.size) files.push([name, value]);
    });
    var draft = {
      key: keyField.value,
      user: user,
      page: location.pathname,
      kind: kind,
      kinds: keyField.getAttribute("data-kinds"),
      title: titleOf(),
      saved: Date.now(),
      fields: fields,
      files: files
    };
    return write(function (drafts) { drafts.put(draft); }).then(function () {
      form.setAttribute("data-kept", "");
    });
  }

  /* Puts a draft back into the form, in the form's own order, so a district
     is chosen before the upazilas it narrows. True if its files could not
     be put back (an older phone). */
  function fill(draft) {
    var values = {};
    var files = {};
    draft.fields.forEach(function (pair) { (values[pair[0]] = values[pair[0]] || []).push(pair[1]); });
    draft.files.forEach(function (pair) { (files[pair[0]] = files[pair[0]] || []).push(pair[1]); });
    var lost = false;

    Array.prototype.forEach.call(form.elements, function (field) {
      var name = field.name;
      var given = values[name] || [];
      if (!name || name === "csrfmiddlewaretoken" || name === keyField.name || field.disabled) return;
      if (field.tagName === "BUTTON" || field.tagName === "FIELDSET") return;
      if (field.type === "file") {
        if (!files[name]) return;
        try {
          var list = new DataTransfer();
          files[name].forEach(function (file) { list.items.add(file); });
          field.files = list.files;
        } catch (error) {
          lost = true;
          return;
        }
      } else if (field.type === "checkbox" || field.type === "radio") {
        var checked = given.indexOf(field.value) !== -1;
        if (field.checked === checked) return;
        field.checked = checked;
      } else if (field.tagName === "SELECT" && field.multiple) {
        Array.prototype.forEach.call(field.options, function (option) {
          option.selected = given.indexOf(option.value) !== -1;
        });
      } else {
        if (!given.length) return;
        var value = given.shift();
        if (field.value === value) return;
        field.value = value;
      }
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.dispatchEvent(new Event("change", { bubbles: true }));
    });
    return lost;
  }

  function wireForm() {
    var sending = false;
    var saveButton = form.querySelector("[data-cns-keep]");

    // A change after saving makes the form unsaved again.
    ["input", "change"].forEach(function (type) {
      form.addEventListener(type, function (event) {
        if (event.isTrusted) form.removeAttribute("data-kept");
      });
    });

    if (saveButton) {
      saveButton.hidden = false;
      saveButton.addEventListener("click", function () {
        keep().then(function () {
          say("Saved as a draft on this device. It has not been sent: open it from this form when you have signal, then press Create.");
          show();
        }, couldNotKeep);
      });
    }

    form.addEventListener("submit", function (event) {
      if (sending || event.defaultPrevented) return;
      event.preventDefault();
      var submitter = event.submitter && event.submitter.form === form ? event.submitter : undefined;
      keep().then(function () { return true; }, function () { return false; }).then(function (saved) {
        if (saved && navigator.onLine === false) {
          say("No signal, so this " + kind + " was saved as a draft on this device instead. Open it from this form when you have signal, then press Create.", "warn");
          show();
          return;
        }
        sending = true;
        if (form.requestSubmit) form.requestSubmit(submitter);
        else form.submit();
      });
    });
  }

  function couldNotKeep() {
    say("This device could not save the draft. Its storage may be full, or turned off in a private window.", "danger");
  }

  function openDraft() {
    if (!keyField.value) keyField.value = newKey();
    wireForm();
    var wanted = new URLSearchParams(location.search).get("draft");
    if (!wanted) return undefined;
    return mine().then(function (drafts) {
      var draft = drafts.filter(function (one) {
        return one.key === wanted && one.page === location.pathname;
      })[0];
      if (!draft) {
        say("That draft is no longer on this device. It may have been sent already.", "warn");
        return;
      }
      keyField.value = draft.key;
      var lost = fill(draft);
      form.setAttribute("data-kept", "");
      say("This is the draft saved " + when(draft.saved) + ". Check it, then press Create to send it." +
          (lost ? " Its photographs and signed form could not be put back on this device: add them again." : ""));
    });
  }

  /* ---- What is waiting --------------------------------------------------- */

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function when(time) {
    return new Date(time).toLocaleString([], {
      day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"
    });
  }

  function count(n) {
    return n === 1 ? "1 draft" : n + " drafts";
  }

  function say(text, tone) {
    notice.textContent = "";
    var box = element("div", "cns-note" + (tone ? " cns-note--" + tone : ""));
    box.setAttribute("role", "status");
    box.appendChild(element("p", "", text));
    notice.appendChild(box);
    holder.hidden = false;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function listOf(drafts) {
    var box = element("div", "cns-note cns-kept");
    var body = element("div", "cns-kept__body");
    body.appendChild(element("p", "", count(drafts.length) + " saved on this device and not sent yet. " +
                                      "Open one, check it, then press Create to send it."));
    var list = element("ul", "cns-kept__list");
    drafts.forEach(function (draft) {
      var item = element("li", "cns-kept__item");
      item.appendChild(element("span", "cns-kept__name", draft.title || "Untitled " + draft.kind));
      item.appendChild(element("span", "cns-kept__when", "Saved " + when(draft.saved)));
      var open = element("a", "cns-btn cns-btn--sm", "Open");
      open.href = draft.page + "?draft=" + encodeURIComponent(draft.key);
      var remove = element("button", "cns-btn cns-btn--sm cns-btn--quiet", "Delete");
      remove.type = "button";
      remove.addEventListener("click", function () {
        if (!window.confirm("Delete this draft? It has not been sent, and it cannot be brought back.")) return;
        write(function (store) { store.delete(draft.key); }).then(show, couldNotKeep);
      });
      var actions = element("span", "cns-kept__actions");
      actions.appendChild(open);
      actions.appendChild(remove);
      item.appendChild(actions);
      list.appendChild(item);
    });
    body.appendChild(list);
    box.appendChild(body);
    return box;
  }

  function summaryOf(drafts) {
    var pages = [];
    var counts = {};
    drafts.forEach(function (draft) {
      if (!counts[draft.page]) {
        counts[draft.page] = { kinds: draft.kinds, n: 0 };
        pages.push(draft.page);
      }
      counts[draft.page].n += 1;
    });
    var box = element("div", "cns-note");
    var line = element("p", "", count(drafts.length) + " saved on this device " +
                                (drafts.length === 1 ? "is" : "are") + " waiting to be sent: ");
    pages.forEach(function (page, i) {
      if (i) line.appendChild(document.createTextNode(", "));
      var link = element("a", "cns-link", counts[page].kinds + " (" + counts[page].n + ")");
      link.href = page;
      line.appendChild(link);
    });
    line.appendChild(document.createTextNode("."));
    box.appendChild(line);
    return box;
  }

  function show() {
    return mine().then(function (drafts) {
      var open = keyField ? keyField.value : "";
      var here = form ? drafts.filter(function (draft) {
        return draft.page === location.pathname && draft.key !== open;
      }) : [];
      var elsewhere = drafts.filter(function (draft) {
        return !form || draft.page !== location.pathname;
      });
      listing.textContent = "";
      if (here.length) listing.appendChild(listOf(here));
      if (elsewhere.length) listing.appendChild(summaryOf(elsewhere));
      holder.hidden = !notice.firstChild && !listing.firstChild;
    });
  }

  function start() {
    var sent = holder.getAttribute("data-sent");
    var dropped = sent ? write(function (store) { store.delete(sent); }) : Promise.resolve();
    dropped.catch(function () {}).then(function () {
      return form ? openDraft() : undefined;
    }).then(show).catch(function () {});
  }

  // After console.js and enhance.js have set the form up: lists narrowed,
  // pickers made, upload boxes wired.
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
