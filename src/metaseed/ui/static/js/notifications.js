// Notifications: the one script that draws them, on every page that shows them
// (docs/architecture/ui-helpers.md, Notifications).
//
// A notification that enters #notification-container, however it arrived (a
// swap, an out-of-band swap that replaces the container, showNotification, or
// a script's own insertion), is armed: an error or a warning gets a close
// button and stays until closed; a success or an info fades after five
// seconds. A host page that embeds metaseed's Spec Builder editor loads this
// file too.

function armNotification(notification) {
    if (notification.dataset.armed) return;
    notification.dataset.armed = '1';
    if (notification.classList.contains('notification-error')
            || notification.classList.contains('notification-warning')) {
        var close = document.createElement('button');
        close.type = 'button';
        close.className = 'notification-close';
        close.setAttribute('aria-label', 'Dismiss');
        close.textContent = '×';
        close.addEventListener('click', function() { notification.remove(); });
        notification.appendChild(close);
        return;
    }
    setTimeout(function() {
        notification.style.opacity = '0';
        setTimeout(function() { notification.remove(); }, 200);
    }, 5000);
}

function armNotifications() {
    document.querySelectorAll('#notification-container .notification').forEach(armNotification);
}

// The body, not the container, is watched: an out-of-band swap replaces the
// container element itself.
new MutationObserver(function(records) {
    records.forEach(function(record) {
        record.addedNodes.forEach(function(node) {
            if (node.nodeType === Node.ELEMENT_NODE
                    && node.closest('#notification-container, .notification')) {
                armNotifications();
            }
        });
    });
}).observe(document.body, {childList: true, subtree: true});

function showNotification(message, type) {
    var container = document.getElementById('notification-container');
    if (!container) return;

    var notification = document.createElement('div');
    notification.className = 'notification notification-' + (type || 'info');
    notification.textContent = message;
    container.appendChild(notification);
    armNotification(notification);
}

// A response that leaves the page (HX-Redirect, or the refreshPage trigger)
// would take its notifications with it: they are kept, as kind and text, for
// the page that follows.
var NOTICES_KEY = 'metaseed-notices';

document.addEventListener('htmx:beforeOnLoad', function(e) {
    var xhr = e.detail.xhr;
    if (!xhr) return;
    var leaves = xhr.getResponseHeader('HX-Redirect')
        || (xhr.getResponseHeader('HX-Trigger') || '').includes('refreshPage');
    if (!leaves) return;
    var page = new DOMParser().parseFromString(xhr.responseText || '', 'text/html');
    var notices = [];
    page.querySelectorAll('.notification').forEach(function(n) {
        var kind = ['error', 'warning', 'success', 'info'].find(function(k) {
            return n.classList.contains('notification-' + k);
        });
        notices.push({type: kind || 'info', text: n.textContent.trim()});
    });
    if (notices.length) sessionStorage.setItem(NOTICES_KEY, JSON.stringify(notices));
});

function showKeptNotices() {
    var kept = sessionStorage.getItem(NOTICES_KEY);
    if (!kept) return;
    sessionStorage.removeItem(NOTICES_KEY);
    JSON.parse(kept).forEach(function(n) { showNotification(n.text, n.type); });
}

armNotifications();
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', showKeptNotices);
} else {
    showKeptNotices();
}
