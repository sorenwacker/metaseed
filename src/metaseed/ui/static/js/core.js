// Metaseed Core UI Functionality

// A count with its noun in the number it needs: countOf(1, 'item') is
// "1 item", countOf(2, 'entity', 'entities') "2 entities". The templates'
// `count` macro does the same (docs/architecture/ui-helpers.md).
function countOf(n, singular, plural) {
    return n + ' ' + (Number(n) === 1 ? singular : (plural || singular + 's'));
}

// Handle collapsible sections
document.addEventListener('click', function(e) {
    var header = e.target.closest('.collapsible-header');
    if (header) {
        var collapsible = header.closest('.collapsible');
        collapsible.classList.toggle('open');
    }
});

// Handle inline table toggle (clicking on title area)
document.addEventListener('click', function(e) {
    var title = e.target.closest('.inline-table-title');
    if (title) {
        var section = title.closest('.inline-table-section');
        section.classList.toggle('collapsed');
    }
});

// A notification that arrives, however it arrived: an error or a warning gets
// a close button and stays until closed; a success or an info fades after five
// seconds (docs/architecture/ui-helpers.md, Notifications).
function armNotification(notification) {
    if (notification.dataset.armed) return;
    notification.dataset.armed = '1';
    if (notification.classList.contains('notification-error')
            || notification.classList.contains('notification-warning')) {
        var close = document.createElement('button');
        close.type = 'button';
        close.className = 'notification-close';
        close.setAttribute('aria-label', 'Dismiss');
        close.textContent = '\u00d7';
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

document.addEventListener('htmx:afterSettle', armNotifications);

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

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', showKeptNotices);
} else {
    showKeptNotices();
}

// Handle delete confirmation
function confirmDelete(nodeId, nodeLabel) {
    return confirm('Delete "' + nodeLabel + '"?');
}

// Handle page refresh trigger (e.g., after import)
document.body.addEventListener('htmx:afterRequest', function(e) {
    var triggerHeader = e.detail.xhr && e.detail.xhr.getResponseHeader('HX-Trigger');
    if (triggerHeader && triggerHeader.includes('refreshPage')) {
        window.location.reload();
    }
});

// Reset file input after upload (to allow re-uploading same file)
document.addEventListener('htmx:afterRequest', function(e) {
    if (e.target.type === 'file') {
        e.target.value = '';
    }
});

function showNotification(message, type) {
    var container = document.getElementById('notification-container');
    if (!container) return;

    var notification = document.createElement('div');
    notification.className = 'notification notification-' + (type || 'info');
    notification.textContent = message;
    container.appendChild(notification);
    armNotification(notification);
}

// Graph polling functions (used by graph.js)
var graphPollingInterval = null;

function startGraphPolling() {
    // Poll for MCP changes from external processes (Claude Code via stdio)
    // The /api/graph endpoint reloads from disk to pick up changes
    if (graphPollingInterval) return;

    graphPollingInterval = setInterval(function() {
        // graphIsVisible() covers the closed panel and the background tab
        // alike; checking the panel here is how a hidden tab kept polling.
        if (graphIsVisible()) {
            loadGraph();
        }
    }, 2000);
}

function stopGraphPolling() {
    if (graphPollingInterval) {
        clearInterval(graphPollingInterval);
        graphPollingInterval = null;
    }
}

// Validate entire dataset
function validateDataset() {
    var btn = document.getElementById('validate-btn');
    var panel = document.getElementById('validation-panel');
    var results = document.getElementById('validation-results');

    btn.disabled = true;
    btn.textContent = 'Validating...';

    fetch(BASE_URL + '/api/validate')
        .then(function(response) { return response.json(); })
        .then(function(data) {
            btn.disabled = false;
            btn.textContent = 'Validate';

            if (data.error) {
                showNotification('Validation error: ' + data.error, 'error');
                return;
            }

            // Build results HTML
            var html = '<div class="validation-summary">';
            html += '<span class="validation-total">Total: ' + escapeHtml(data.total) + '</span>';
            html += '<span class="validation-valid">Valid: ' + escapeHtml(data.valid) + '</span>';
            html += '<span class="validation-invalid">Invalid: ' + escapeHtml(data.invalid) + '</span>';
            html += '</div>';

            if (data.invalid > 0) {
                html += '<div class="validation-errors" data-testid="validation-errors">';
                data.results.forEach(function(r) {
                    if (!r.valid) {
                        html += '<div class="validation-item invalid">';
                        var heading = escapeHtml(r.entity_type) + ': ' + escapeHtml(r.label);
                        // A record of the tree opens its form; the dataset's own
                        // issues have no form to open.
                        html += r.entity_type === 'Dataset'
                            ? '<strong>' + heading + '</strong>'
                            : '<button type="button" class="validation-record" data-type="'
                                + escapeHtml(r.entity_type) + '" data-id="' + escapeHtml(r.id)
                                + '" onclick="openValidatedRecord(this.dataset.type, this.dataset.id)">'
                                + heading + '</button>';
                        html += '<ul>';
                        r.errors.forEach(function(e) {
                            html += '<li data-testid="validation-error-' + escapeHtml(e.field) + '"><strong>'
                                + escapeHtml(e.field_label || e.field) + '</strong>: ' + escapeHtml(e.message) + '</li>';
                        });
                        html += '</ul></div>';
                    }
                });
                html += '</div>';
            } else {
                html += '<div class="validation-success" data-testid="validation-success">All entities are valid!</div>';
            }

            // What no source could be asked about: said, so a pass is not
            // read as "every term checked", and not counted as invalid.
            var notChecked = data.not_checked || [];
            if (notChecked.length > 0) {
                html += '<div class="hub-status status-block-warning" data-testid="validation-not-checked">';
                html += '<strong>Not checked (' + escapeHtml(notChecked.length) + ')</strong><ul>';
                notChecked.forEach(function(w) {
                    html += '<li>' + escapeHtml(w.entity_type) + ' ' + escapeHtml(w.label)
                        + ', <code>' + escapeHtml(w.field) + '</code>: ' + escapeHtml(w.message) + '</li>';
                });
                html += '</ul></div>';
            }

            results.innerHTML = html;
            panel.classList.remove('hidden');
        })
        .catch(function(err) {
            btn.disabled = false;
            btn.textContent = 'Validate';
            showNotification('Validation failed: ' + err.message, 'error');
        });
}

// Open a record named in the validation panel; the panel stays, to work down
// the list.
function openValidatedRecord(entityType, nodeId) {
    htmx.ajax('GET', BASE_URL + '/form/' + encodeURIComponent(entityType) + '/'
        + encodeURIComponent(nodeId), {target: '#main', swap: 'innerHTML'});
}

function closeValidationPanel() {
    document.getElementById('validation-panel').classList.add('hidden');
}

var _dcatCard = null;

function showDcatCard() {
    var btn = document.getElementById('dcat-btn');
    var panel = document.getElementById('dcat-panel');
    var content = document.getElementById('dcat-card-content');

    btn.disabled = true;

    fetch(BASE_URL + '/api/dcat')
        .then(function(response) { return response.json(); })
        .then(function(data) {
            btn.disabled = false;

            if (data.error) {
                showNotification('DCAT error: ' + data.error, 'error');
                return;
            }

            _dcatCard = data;


            var name = data.title || data.identifier || 'this dataset';
            var html = '<p class="dcat-card-hint">Catalog/discovery metadata for <strong>'
                + escapeHtml(name) + '</strong> — what a data portal or a FAIR tool (F-UJI) would ingest.</p>';
            if (data.missing_notice) {
                html += '<p class="dcat-card-missing" data-testid="dcat-missing">'
                    + escapeHtml(data.missing_notice) + '</p>';
            }

            // Editor for explicit catalog metadata (needed for profiles whose
            // root entity is not a dataset container, e.g. Darwin Core).
            var m = data.metadata || {};
            html += '<details class="dcat-card-meta"><summary>Edit catalog metadata</summary>'
                + '<form class="dcat-meta-form" onsubmit="saveDcatMetadata(event)">'
                + '<label>Title<input name="title" value="' + escapeHtml(m.title) + '"></label>'
                + '<label>Description<textarea name="description" rows="2">' + escapeHtml(m.description) + '</textarea></label>'
                + '<label>Publisher<input name="publisher" value="' + escapeHtml(m.publisher) + '"></label>'
                + '<label>License<input name="license" value="' + escapeHtml(m.license) + '"></label>'
                + '<label>Keywords <span class="dcat-meta-hint">(comma-separated)</span>'
                + '<input name="keywords" value="' + escapeHtml(m.keywords) + '"></label>'
                + '<button type="submit" class="btn btn-secondary btn-sm">Save metadata</button>'
                + '</form></details>';

            html += '<div class="dcat-card-actions">'
                + '<button class="btn btn-secondary btn-sm" onclick="dcatCopy(\'turtle\')">Copy Turtle</button>'
                + '<button class="btn btn-secondary btn-sm" onclick="dcatDownload(\'turtle\')">Download .ttl</button>'
                + '<button class="btn btn-secondary btn-sm" onclick="dcatCopy(\'jsonld\')">Copy JSON-LD</button>'
                + '<button class="btn btn-secondary btn-sm" onclick="dcatDownload(\'jsonld\')">Download .jsonld</button>'
                + '</div>';
            html += '<h4>Turtle</h4><pre class="dcat-card-pre">' + escapeHtml(data.turtle) + '</pre>';
            html += '<h4>JSON-LD</h4><pre class="dcat-card-pre">' + escapeHtml(data.jsonld) + '</pre>';

            content.innerHTML = html;
            panel.classList.remove('hidden');
        })
        .catch(function(err) {
            btn.disabled = false;
            showNotification('DCAT failed: ' + err.message, 'error');
        });
}

function dcatCopy(fmt) {
    if (!_dcatCard) { return; }
    var text = fmt === 'turtle' ? _dcatCard.turtle : _dcatCard.jsonld;
    navigator.clipboard.writeText(text).then(function() {
        showNotification('Copied ' + (fmt === 'turtle' ? 'Turtle' : 'JSON-LD'), 'success');
    });
}

function dcatDownload(fmt) {
    if (!_dcatCard) { return; }
    var text = fmt === 'turtle' ? _dcatCard.turtle : _dcatCard.jsonld;
    var ext = fmt === 'turtle' ? 'ttl' : 'jsonld';
    var blob = new Blob([text], { type: 'text/plain' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = (_dcatCard.identifier || 'dataset') + '.' + ext;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}

function saveDcatMetadata(event) {
    event.preventDefault();
    var body = new URLSearchParams(new FormData(event.target));
    fetch(BASE_URL + '/api/dcat/metadata', { method: 'POST', body: body })
        .then(function(response) {
            if (!response.ok) { throw new Error('HTTP ' + response.status); }
            return response.json();
        })
        .then(function(data) {
            if (data.save_warning) {
                showNotification('Catalog metadata kept in this session but not saved: ' + data.save_warning, 'warning');
            } else {
                showNotification('Catalog metadata saved', 'success');
            }
            showDcatCard();  // refresh the card with the new values
        })
        .catch(function(err) {
            showNotification('Save failed: ' + err.message, 'error');
        });
}

function closeDcatPanel() {
    document.getElementById('dcat-panel').classList.add('hidden');
}


// Repository import on the New Dataset screen: each identifier is its own
// request, and the server names this event after each row is swapped in. The
// bar counts the rows that are no longer waiting; an imported dataset is
// announced, since its row may be below the fold.
document.body.addEventListener('importRecordDone', function(e) {
    var detail = e.detail || {};
    var bar = document.getElementById('import-progress');
    if (bar) {
        var done = document.querySelectorAll(
            '[data-testid="import-row"]:not([data-status="waiting"])'
        ).length;
        bar.value = done;
        var label = document.getElementById('import-progress-label');
        if (label) label.textContent = done + ' of ' + bar.max + ' done';
    }
    if (detail.status === 'imported') {
        showNotification('Imported ' + detail.name, 'success');
    }
});
