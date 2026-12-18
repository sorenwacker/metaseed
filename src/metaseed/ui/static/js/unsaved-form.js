// A form that has been typed into and not saved asks before it is left (#845).
//
// A record form or a nested row form holds what is typed until it is saved;
// a request that replaces it (opening one of its rows, Back, the breadcrumb,
// another record) dropped the typed values without a word. Forms marked
// data-unsaved-warning are watched; see docs/architecture/ui-helpers.md.
(function () {
    'use strict';

    var QUESTION = 'This form has changes that are not saved. Leave it and lose them?';
    var changed = null; // the watched form typed into since it was last shown

    function markChanged(evt) {
        var form = evt.target.closest ? evt.target.closest('form[data-unsaved-warning]') : null;
        if (form) {
            changed = form;
        }
    }

    function unsavedForm() {
        // A form that was saved or left is no longer in the page.
        if (changed && !document.contains(changed)) {
            changed = null;
        }
        return changed;
    }

    document.addEventListener('input', markChanged, true);
    document.addEventListener('change', markChanged, true);

    document.addEventListener('htmx:confirm', function (evt) {
        var form = unsavedForm();
        var target = evt.detail.target;
        // The form's own requests save it; a request whose target does not
        // hold the form (a table's + Add, a cell) leaves it in place.
        if (!form || form.contains(evt.detail.elt) || !target || !target.contains(form)) {
            return;
        }
        evt.preventDefault();
        if (window.confirm(QUESTION)) {
            changed = null;
            evt.detail.issueRequest();
        }
    });

    window.addEventListener('beforeunload', function (evt) {
        if (unsavedForm()) {
            evt.preventDefault();
            evt.returnValue = '';
        }
    });
})();
