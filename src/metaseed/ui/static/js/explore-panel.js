// The explorer's entity panel and sidebar sections: everything a profile says
// about an entity, its fields, its rules, and itself. Served by metaseed and
// used by every host that renders the explorer (metaseed's own page and the
// hub's), so the two cannot drift apart.
//
// Contract: the graph payload from /explore/graph carries, per node,
// data.{name, description, ontology_term, seek, fields[], rules[]} and, at the
// top level, rules{profile: [...]}, rule_diffs[{name, variants}] and
// profiles_meta{profile: {...}}. A rule entry with `variants` holds every
// profile's version ({profile, rule|null}). The page
// provides #editor-panel, #editor-title, #editor-content, and optionally
// #rules-section/#rules-list/#rules-count and #profile-section/#profile-meta,
// and loads escape.js (escapeHtml) before this file.

// The attributes a field has set beyond name/type/required/items: shown as
// name: value rows, so a plain field is one line and a bound one several.
// Each compared profile's name as a person reads it, its display name and
// version (*MIAPPE 1.1*), keyed as the graph keys profiles (`miappe/1.1`).
// The profile's name alone read *MIAPPE* twice for two versions of it.
let profileNames = {};

// Take the names of the profiles a graph holds, from its `profiles_meta`.
function nameProfiles(metaByProfile) {
    profileNames = Object.fromEntries(Object.entries(metaByProfile || {}).map(
        ([key, meta]) => [key, `${meta.display_name || meta.name} ${meta.version}`]));
}

function profileName(key) {
    return profileNames[key] || key;
}

function renderFieldDetails(details) {
    const rows = Object.entries(details || {}).map(([key, value]) => {
        const shown = (value !== null && typeof value === 'object' && !Array.isArray(value))
            ? Object.entries(value).map(([k, v]) => `${escapeHtml(k)}=${escapeHtml(v)}`).join(', ')
            : escapeHtml(Array.isArray(value) ? value.join(', ') : value);
        return `<div class="field-detail"><span class="field-detail-key">${escapeHtml(key)}</span> ${shown}</div>`;
    });
    return rows.length ? `<div class="field-details">${rows.join('')}</div>` : '';
}

// A validation rule: its name, what it checks, and the parameters it sets.
function renderRule(rule) {
    // Class names are the panel's own (explore-rule-*): the hub's spec builder
    // styles a `.rule-item` of its own as a one-line flex row, and sharing the
    // name squeezed these cards into columns a few words wide.
    const skip = new Set(['name', 'description', 'type', 'applies_to', 'message']);
    const params = Object.entries(rule).filter(([k]) => !skip.has(k))
        .map(([k, v]) => `<span class="explore-rule-param">${escapeHtml(k)}=${escapeHtml(Array.isArray(v) ? v.join(', ') : v)}</span>`).join(' ');
    const applies = Array.isArray(rule.applies_to) ? rule.applies_to.join(', ') : (rule.applies_to || 'all');
    return `<div class="explore-rule" data-testid="rule-${escapeHtml(rule.name)}">
        <div class="explore-rule-header"><strong>${escapeHtml(rule.name)}</strong> <code>${escapeHtml(rule.type || '')}</code></div>
        ${rule.description ? `<div class="explore-rule-description">${escapeHtml(rule.description)}</div>` : ''}
        <div class="explore-rule-meta"><span class="explore-rule-param">applies to ${escapeHtml(applies)}</span>${params ? ' ' + params : ''}</div>
        ${rule.message ? `<div class="explore-rule-message">"${escapeHtml(rule.message)}"</div>` : ''}
    </div>`;
}

// A rule as listed: one card, or -- when the compared profiles define it
// differently or not all define it (`variants`) -- one card per profile, side
// by side, so no profile's version is hidden behind the first one found.
function renderRuleEntry(entry) {
    if (!entry.variants) return renderRule(entry);
    const cells = entry.variants.map(variant => `<div class="explore-rule-variant">
        <span class="profile-tag sm">${escapeHtml(profileName(variant.profile))}</span>
        ${variant.rule ? renderRule(variant.rule) : `<div class="explore-rule-absent"><em>not defined</em></div>`}
    </div>`).join('');
    return `<div class="explore-rule-diff" data-testid="rule-diff-${escapeHtml(entry.name)}">
        <div class="explore-rule-header"><strong>${escapeHtml(entry.name)}</strong> <span class="explore-rule-param">differs between profiles</span></div>
        <div class="explore-rule-variants">${cells}</div>
    </div>`;
}

// The sidebar's entries: the base profile's rules in its order, each that
// differs carrying every profile's version, then the differing rules the
// base profile does not define at all.
function sidebarRuleEntries(rulesByProfile, baseProfile, ruleDiffs) {
    const rules = (baseProfile && rulesByProfile[baseProfile]) || Object.values(rulesByProfile || {})[0] || [];
    const diffs = new Map((ruleDiffs || []).map(d => [d.name, d]));
    const entries = rules.map(rule => diffs.has(rule.name) ? {...rule, variants: diffs.get(rule.name).variants} : rule);
    const listed = new Set(rules.map(rule => rule.name));
    for (const diff of diffs.values()) {
        if (!listed.has(diff.name)) entries.push(diff);
    }
    return entries;
}

// The sidebar's list of every rule of the base profile, and of every rule the
// compared profiles disagree on.
function renderRules(rulesByProfile, baseProfile, ruleDiffs) {
    const section = document.getElementById('rules-section');
    const list = document.getElementById('rules-list');
    const count = document.getElementById('rules-count');
    if (!section || !list) return;
    const entries = sidebarRuleEntries(rulesByProfile, baseProfile, ruleDiffs);
    if (!entries.length) { section.style.display = 'none'; list.innerHTML = ''; return; }
    if (count) count.textContent = `(${entries.length})`;
    list.innerHTML = entries.map(renderRuleEntry).join('');
    section.style.display = '';
}

// The sidebar's block about the profile itself: what the builder's profile
// form holds. Laid out as a heading, a subtitle and a paragraph -- a key/value
// grid squeezed the description into a column a few words wide.
function renderProfileMeta(metaByProfile, baseProfile) {
    const section = document.getElementById('profile-section');
    const target = document.getElementById('profile-meta');
    if (!section || !target) return;
    const meta = (baseProfile && metaByProfile[baseProfile]) || Object.values(metaByProfile || {})[0];
    if (!meta) { section.style.display = 'none'; target.innerHTML = ''; return; }
    const facts = [
        meta.root_entity ? `root entity <code>${escapeHtml(meta.root_entity)}</code>` : '',
        meta.ontology ? `ontology <code>${escapeHtml(meta.ontology)}</code>` : '',
    ].filter(Boolean).join(' · ');
    target.innerHTML = `
        <div class="profile-title">${escapeHtml(meta.display_name || meta.name)}</div>
        <div class="profile-subtitle"><code>${escapeHtml(meta.name)}</code> ${escapeHtml(meta.version)}</div>
        ${meta.description ? `<p class="profile-description">${escapeHtml(meta.description)}</p>` : ''}
        ${facts ? `<div class="profile-facts">${facts}</div>` : ''}`;
    section.style.display = '';
}

// The entity's SEEK mapping, when the profile declares one: which ISA role it
// plays, the installed template it binds, the extended metadata it carries.
function renderSeek(seek) {
    if (!seek || !Object.keys(seek).length) return '';
    const rows = Object.entries(seek).map(([k, v]) => {
        const shown = (v && typeof v === 'object') ? Object.entries(v).map(([a, b]) => `${escapeHtml(a)} → ${escapeHtml(b)}`).join(', ') : escapeHtml(v);
        return `<div class="field-detail"><span class="field-detail-key">${escapeHtml(k)}</span> ${shown}</div>`;
    });
    return `<div class="form-section" data-testid="entity-seek"><label class="form-label">SEEK mapping</label><div class="field-details">${rows.join('')}</div></div>`;
}

/* A glyph per diff state, so the state survives without colour.
 *
 * Roughly one man in twelve cannot separate the green and the red, which is
 * exactly the common/removed distinction this panel leans on. The glyph is the
 * primary signal and the colour reinforces it.
 */
const DIFF_GLYPHS = {
    unchanged: '=',
    added: '+',
    removed: '\u2212',
    modified: '~',
    conflict: '!'
};

const DIFF_LABELS = {
    unchanged: 'in both, identical',
    added: 'only in the second',
    removed: 'only in the first',
    modified: 'in both, differing',
    conflict: 'the two disagree'
};

function renderDiffGlyph(diffType) {
    const glyph = DIFF_GLYPHS[diffType];
    if (!glyph) return '';
    return `<span class="diff-glyph" title="${escapeHtml(DIFF_LABELS[diffType] || diffType)}">${glyph}</span>`;
}

function renderFieldRow(field) {
    const target = field.items ? ` → <code>${escapeHtml(field.items)}</code>` : '';
    const profiles = (field.profiles || []).map(p => `<span class="profile-tag sm">${escapeHtml(profileName(p))}</span>`).join('');
    const vocabulary = field.vocabulary && field.vocabulary.length
        ? `<details class="field-vocabulary"><summary>controlled vocabulary (${field.vocabulary.length} terms)</summary><ul>${field.vocabulary.map(term => `<li>${escapeHtml(term)}</li>`).join('')}</ul></details>`
        : '';
    // Each changed attribute with its old value on a `-` line and its new one
    // on a `+` line. Naming the attribute alone said what moved, not from what.
    const changed = (field.changes || []).map(change => {
        const [before, after] = change.values;
        const value = v => v === null || v === undefined ? '<em>(none)</em>' : escapeHtml(v);
        return `<div class="field-diff-change" data-testid="change-${escapeHtml(change.attribute)}">
            <span class="field-diff-attribute">${escapeHtml(change.attribute)}</span>
            <div class="field-side base"><code>-</code> ${value(before)}</div>
            <div class="field-side compare"><code>+</code> ${value(after)}</div>
        </div>`;
    }).join('');
    // Naming the changed attributes says what moved but not where from or to.
    // Both profiles' versions of the field, base first, answer that.
    const sides = field.sides || [];
    // The type lines only when type, required or target changed: identical
    // `- string` and `+ string` lines claim a change that is not there.
    const bothPresent = sides.length === 2 && sides[0].present && sides[1].present;
    const showSides = sides.length === 2 && field.diff_type && field.diff_type !== 'unchanged'
        && (!bothPresent || sidesDiffer(sides[0], sides[1]));
    const twoSided = showSides
        ? `<div class="field-diff-sides">${sides.map((side, index) => {
            const mark = index === 0 ? '-' : '+';
            const cls = index === 0 ? 'base' : 'compare';
            if (!side.present) {
                return `<div class="field-side absent"><code>${mark}</code> <em>not in ${escapeHtml(profileName(side.profile))}</em></div>`;
            }
            const target = side.items ? ` &rarr; <code>${escapeHtml(side.items)}</code>` : '';
            const req = side.required ? '<span class="required">*</span>' : '';
            return `<div class="field-side ${cls}"><code>${mark}</code> <code>${escapeHtml(side.type)}</code>${req}${target}</div>`;
        }).join('')}</div>` : '';
    return `<div class="field-diff-item ${escapeHtml(field.diff_type || '')}" data-testid="field-${escapeHtml(field.name)}">
        <div class="field-diff-header">
            <span>${renderDiffGlyph(field.diff_type)}${field.required ? '*' : ''}${escapeHtml(field.name)}</span>
            <code>${escapeHtml(field.type)}</code>${target}
        </div>
        <div class="field-diff-profiles">${profiles}</div>
        ${renderFieldDetails(field.details)}
        ${vocabulary}
        ${changed}
        ${twoSided}
    </div>`;
}

// Fill the panel for one graph node. `node` is the vis.js node whose `data`
// the graph payload produced.
function renderEntityPanel(node) {
    document.getElementById('editor-title').textContent = node.data.name;
    const fields = node.data.fields || [];
    let html = '';
    if (node.data.description || node.data.ontology_term) {
        html += `<div class="form-section entity-about" data-testid="entity-about">
            ${node.data.description ? `<p>${escapeHtml(node.data.description)}</p>` : ''}
            ${node.data.ontology_term ? `<code class="term">${escapeHtml(node.data.ontology_term)}</code>` : ''}
        </div>`;
    }
    html += `<div class="form-section">
            <label class="form-label">Status</label>
            <span class="diff-badge ${escapeHtml(node.data.diff_type || '')}">${escapeHtml(node.data.diff_type || '')}</span>
        </div>
        <div class="form-section">
            <label class="form-label">Present in</label>
            <div class="profile-tags">${Object.entries(node.data.profiles || {}).filter(([, present]) => present).map(([p]) => `<span class="profile-tag">${escapeHtml(profileName(p))}</span>`).join('')}</div>
        </div>`;
    html += renderSeek(node.data.seek);
    if (fields.length) {
        html += `<div class="form-section"><label class="form-label">Fields (${fields.length})</label><div class="field-diff-list">${fields.map(renderFieldRow).join('')}</div></div>`;
    }
    const rules = node.data.rules || [];
    if (rules.length) {
        html += `<div class="form-section" data-testid="entity-rules"><label class="form-label">Validation rules (${rules.length})</label>${rules.map(renderRuleEntry).join('')}</div>`;
    }
    document.getElementById('editor-content').innerHTML = html;
    document.getElementById('editor-panel').classList.add('open');
}

function selectEntity(nodeId) {
    const node = ERD.getNodes().get(nodeId);
    if (node) renderEntityPanel(node);
}

function closeEditorPanel() {
    document.getElementById('editor-panel').classList.remove('open');
}
