/* ==========================================================================
   Green Spark — console enhancements

   Select2 on dropdowns, DataTables on the lists, CKEditor on the limited-HTML
   fields. All three are progressive: every screen here works with JavaScript
   off, and this file only ever improves what is already on the page. If one
   of the libraries fails to load, the plain control is still there.

   Nothing is configured from an inline <script>: the console runs under the
   site's Content-Security-Policy, so the settings come from data attributes
   the server already wrote.
   ========================================================================== */
(function () {
  "use strict";

  var $ = window.jQuery;

  /* ---- Dropdowns --------------------------------------------------------
     Only where it earns its keep. Select2 on a three-option dropdown is
     slower to use than the browser's own, so it is applied to the long ones. */

  var SELECT2_FROM = 8;

  function enhanceSelects(root) {
    if (!$ || !$.fn || !$.fn.select2) return;
    $(root).find("select[data-enhance='select']").each(function () {
      var el = this;
      if (el.options.length < SELECT2_FROM || el.dataset.select2Done) return;
      el.dataset.select2Done = "1";
      $(el).select2({
        width: "100%",
        dropdownParent: $(el).closest(".cns-field, form"),
        placeholder: el.dataset.placeholder || "",
        allowClear: !el.required
      });
    });
  }

  /* ---- Lists ------------------------------------------------------------
     DataTables is vendored but not attached yet, deliberately.

     ModuleDataView answers with rows shaped {pk, url, cells:[{kind, text,
     truthy}]} -- its own shape, not DataTables' -- so a column definition
     has to render from row.cells[i] and escape the text itself, and the
     ordering parameters DataTables sends (order[0][column]) are not the
     ones apply_sort reads. Wiring it half-way renders every cell as
     [object Object], which is what happened. The server-rendered table
     already pages, sorts, searches and filters correctly; it stays until
     the adapter is written and tested properly. */

  /* ---- Limited-HTML fields ----------------------------------------------
     The toolbar is exactly what apps/content/richtext.py allows: bold,
     italic, a link, and the two kinds of list. A button that produced
     anything else would mean an editor losing work when they pressed save,
     because the validator refuses it by name. */

  function enhanceEditors() {
    var fields = document.querySelectorAll("textarea[data-richtext]");
    if (!fields.length) return;

    /* The UMD build of 44.x puts everything on window.CKEDITOR. This looked
       for CKEDITOR5, found nothing, and returned -- so every limited-HTML
       field in this console was a plain textarea full of visible angle
       brackets, and said nothing about it, from the day the editor was
       vendored until Phase 10 opened one and looked. Both names are checked
       now, because the global has changed between majors before, and a test
       reads the vendored file and asserts the name this line expects. */
    var CK = window.CKEDITOR || window.CKEDITOR5;
    if (!CK || !CK.ClassicEditor) return;
    [].forEach.call(fields, function (area) {
      if (area.dataset.ckDone) return;
      area.dataset.ckDone = "1";

      CK.ClassicEditor.create(area, {
        /* From v44 every installation names its licence. "GPL" is only
           accepted on the npm distribution, which is what is vendored --
           the CDN build refuses it and comes up read-only. */
        licenseKey: "GPL",
        plugins: [
          CK.Essentials, CK.Paragraph, CK.Bold, CK.Italic,
          CK.Link, CK.List
        ],
        toolbar: ["bold", "italic", "|", "link", "|", "bulletedList", "numberedList"],
        link: { addTargetToExternalLinks: true }
      }).then(function (editor) {
        /* An editor nobody can type in is worse than the plain box it
           replaced, and that is exactly what a refused licence produces:
           it renders, it looks right, and it silently will not take a
           keystroke. If that happens, put the textarea back. */
        if (editor.isReadOnly || editor.ui.view.editable.isReadOnly) {
          editor.destroy();
          area.dataset.ckDone = "";
        }
      }).catch(function () {
        /* Leave the plain textarea: it saves perfectly well on its own. */
        area.dataset.ckDone = "";
      });
    });
  }

  /* ---- Calendars and clocks ---------------------------------------------

     The same picker the panel Green Spark had before uses, with its own
     settings: a single date in Y-m-d, the month as a dropdown rather than
     a pair of arrows, and the calendar anchored to the field instead of
     floating at the document root -- which is what "static" means here, and
     what keeps it from being clipped inside a scrolling inline row.

     The arrows are drawn here because flatpickr's defaults are its own SVGs;
     these are the ones in the panel's own markup. Nothing about a field's
     value depends on this running: it is a text input holding the exact
     string the server sent and the server will accept back.
  -------------------------------------------------------------------------- */

  var PREV = '<svg class="cns-pick__arrow" viewBox="0 0 7 11" aria-hidden="true">'
    + '<path d="M5.4 10.8l1.4-1.4-4-4 4-4L5.4 0 0 5.4z" fill="currentColor"/></svg>';
  var NEXT = '<svg class="cns-pick__arrow" viewBox="0 0 7 11" aria-hidden="true">'
    + '<path d="M1.4 10.8L0 9.4l4-4-4-4L1.4 0l5.4 5.4z" fill="currentColor"/></svg>';

  var PICKERS = {
    date: { dateFormat: "Y-m-d" },
    datetime: { dateFormat: "Y-m-d H:i", enableTime: true, time_24hr: true },
    time: { dateFormat: "H:i", enableTime: true, noCalendar: true, time_24hr: true }
  };

  function enhanceDates(root) {
    var flatpickr = window.flatpickr;
    if (!flatpickr) return;

    var fields = (root || document).querySelectorAll("[data-cns-pick]");
    [].forEach.call(fields, function (field) {
      if (field.dataset.pickDone) return;
      var options = PICKERS[field.dataset.cnsPick];
      if (!options) return;
      field.dataset.pickDone = "1";

      var settings = {
        allowInput: true,
        monthSelectorType: "static",
        static: true,
        prevArrow: PREV,
        nextArrow: NEXT
      };
      for (var key in options) {
        if (Object.prototype.hasOwnProperty.call(options, key)) {
          settings[key] = options[key];
        }
      }
      try {
        flatpickr(field, settings);
      } catch (error) {
        /* A text box in the format the placeholder states still saves. */
        field.dataset.pickDone = "";
      }
    });
  }

  function start() {
    enhanceSelects(document);
    enhanceEditors();
    enhanceDates(document);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }

  /* Inline formsets add rows after load; pick those up too. */
  document.addEventListener("cns:rowadded", function (event) {
    var row = (event.detail && event.detail.row) || event.target || document;
    enhanceSelects(row);
    enhanceEditors();
    enhanceDates(row);
  });
})();
