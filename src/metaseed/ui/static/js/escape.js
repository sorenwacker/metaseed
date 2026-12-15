// Data reaches the page as text, never as markup or code (#722; see
// docs/architecture/ui-helpers.md, "Data in the page"). The one definition of
// each helper: every page loads this file before its other scripts, and a host
// that serves metaseed's scripts (the hub's explorer) loads it too.

// A value as HTML text: safe between tags and inside a quoted attribute.
// null and undefined are empty.
function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
        return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
}

// A URL from data, for an href: http, https and mailto pass; any other scheme
// (javascript:, data:) and anything without a scheme becomes '#'. Escape the
// result with escapeHtml before writing it into an attribute.
function safeUrl(value) {
    var url = String(value == null ? '' : value).trim();
    return /^(https?:\/\/|mailto:)/i.test(url) ? url : '#';
}
