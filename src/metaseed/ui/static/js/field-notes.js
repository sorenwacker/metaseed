/**
 * Field notes: the box a form label or table heading with a data-note opens.
 *
 * Drawn here, not as a native title: the browser delays a title tooltip and
 * shows none in an unfocused window, so the notes looked absent. One fixed box
 * serves every element and sits on the body so a scrolling panel cannot clip
 * it. The note is plain text from heading_note: a description paragraph, then
 * "Label: value" lines, laid out as rows. The box stays open while the pointer
 * is on it, so a long note can be scrolled. metaseed-hub loads this file too.
 *
 * A keyboard and a touch screen open it as well: focus that arrives from the
 * keyboard opens the note of the focused input's label, or of its cell's
 * column heading, and a tap on a label or heading opens that note. While it is
 * open for an input, the input's aria-describedby names the box; Esc closes it.
 */
(function () {
    let box = null;
    let anchor = null;
    let hideTimer = null;

    function renderNote(note) {
        const fragment = document.createDocumentFragment();
        // Read by content, not position: heading_note has put the description
        // both first and last. A paragraph of "Label: value" lines (and the
        // Required/Optional line) is rows; any other paragraph is description.
        const isRow = line => /^(Required|Optional)$/.test(line) || /^[A-Z][\w ]*: /.test(line);
        const description = [];
        const rows = [];
        for (const paragraph of note.split('\n\n')) {
            const lines = paragraph.split('\n').filter(Boolean);
            if (lines.length && lines.every(isRow)) rows.push(...lines);
            else if (paragraph.trim()) description.push(paragraph.trim());
        }
        if (description.length) {
            const lead = document.createElement('p');
            lead.className = 'note-tooltip-description';
            lead.textContent = description.join(' ');
            fragment.appendChild(lead);
        }
        if (!rows.length) return fragment;
        const list = document.createElement('dl');
        for (const row of rows) {
            const split = row.indexOf(': ');
            const term = document.createElement('dt');
            const detail = document.createElement('dd');
            if (split < 0) {
                term.textContent = 'Field';
                detail.textContent = row;
            } else {
                term.textContent = row.slice(0, split);
                const value = row.slice(split + 2);
                if (term.textContent === 'Allowed values') {
                    for (const choice of value.split(', ')) {
                        const chip = document.createElement('span');
                        chip.className = 'note-tooltip-chip';
                        chip.textContent = choice;
                        detail.appendChild(chip);
                    }
                } else if (term.textContent === 'Rules') {
                    const items = document.createElement('ul');
                    for (const rule of value.split('; ')) {
                        const item = document.createElement('li');
                        item.textContent = rule;
                        items.appendChild(item);
                    }
                    detail.appendChild(items);
                } else {
                    detail.textContent = value;
                }
            }
            list.append(term, detail);
        }
        fragment.appendChild(list);
        return fragment;
    }

    const BOX_ID = 'field-note';
    let described = null;
    let placedBy = null;
    // Whether the last focus change came from the keyboard: Tab between
    // fields, Enter or an arrow between table cells. A click or a tap into an
    // input does not open its note; the pointer already can.
    let keyboard = false;
    // Whether the last press was a touch: the pointer of a tap leaves at once
    // (a mouseout follows the click), so a note a tap opened stays until a
    // tap elsewhere.
    let touched = false;

    function describe(control) {
        undescribe();
        if (!control) return;
        const ids = (control.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean);
        if (!ids.includes(BOX_ID)) control.setAttribute('aria-describedby', ids.concat(BOX_ID).join(' '));
        described = control;
    }

    function undescribe() {
        if (!described) return;
        const ids = (described.getAttribute('aria-describedby') || '').split(/\s+/)
            .filter(id => id && id !== BOX_ID);
        if (ids.length) described.setAttribute('aria-describedby', ids.join(' '));
        else described.removeAttribute('aria-describedby');
        described = null;
    }

    function hide() {
        clearTimeout(hideTimer);
        if (box) box.hidden = true;
        anchor = null;
        placedBy = null;
        undescribe();
    }

    function hideSoon() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hide, 150);
    }

    function place() {
        const rect = placedBy.getBoundingClientRect();
        box.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - box.offsetWidth - 8))}px`;
        const below = rect.bottom + 4;
        box.style.top = below + box.offsetHeight > window.innerHeight
            ? `${Math.max(8, rect.top - box.offsetHeight - 4)}px`
            : `${below}px`;
    }

    // `source` carries the note; the box is placed below `near`, the input
    // when the keyboard opened it, so the label above stays readable.
    function show(source, near) {
        clearTimeout(hideTimer);
        if (!box) {
            box = document.createElement('div');
            box.id = BOX_ID;
            box.className = 'note-tooltip';
            box.setAttribute('role', 'tooltip');
            box.addEventListener('mouseenter', () => clearTimeout(hideTimer));
            box.addEventListener('mouseleave', hideSoon);
            document.body.appendChild(box);
        }
        if (anchor === source && placedBy === (near || source) && !box.hidden) return;
        anchor = source;
        placedBy = near || source;
        box.replaceChildren(renderNote(source.dataset.note));
        box.hidden = false;
        box.scrollTop = 0;
        place();
    }

    // The element whose note describes `control`: its label, or the heading
    // of its cell's column.
    function noteOf(control) {
        const labelled = Array.from(control.labels || []).find(label => label.dataset.note);
        if (labelled) return labelled;
        const cell = control.closest && control.closest('td[data-col]');
        const table = cell && cell.closest('table');
        if (!table) return null;
        return table.querySelector(`th[data-col="${CSS.escape(cell.dataset.col)}"][data-note]`);
    }

    document.addEventListener('mouseover', event => {
        const target = event.target.closest && event.target.closest('[data-note]');
        if (target) show(target);
    });
    document.addEventListener('mouseout', event => {
        const from = event.target.closest && event.target.closest('[data-note]');
        if (touched || described) return;
        if (from && from === anchor && !from.contains(event.relatedTarget)) hideSoon();
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape') {
            if (box && !box.hidden) hide();
            return;
        }
        if (event.key === 'Tab' || event.key === 'Enter' || event.key.startsWith('Arrow')) keyboard = true;
    }, true);
    document.addEventListener('pointerdown', event => {
        keyboard = false;
        touched = event.pointerType === 'touch';
    }, true);
    document.addEventListener('pointermove', event => {
        if (event.pointerType === 'mouse') touched = false;
    }, true);
    document.addEventListener('focusin', event => {
        if (!keyboard) return;
        const source = noteOf(event.target);
        if (!source) return;
        show(source, event.target.closest('td[data-col]') || event.target);
        describe(event.target);
    });
    document.addEventListener('focusout', event => {
        if (described && event.target === described) hide();
    });
    // A scroll moves the box with what it describes, and closes it once that
    // has left the window: closed at once, a tap's own scroll into view closed
    // the note the tap had opened.
    document.addEventListener('scroll', event => {
        if (!box || box.hidden || box.contains(event.target)) return;
        const rect = placedBy.getBoundingClientRect();
        if (rect.bottom < 0 || rect.top > window.innerHeight) hide();
        else place();
    }, true);
    // A press elsewhere closes the box; one on the label or heading it is
    // open for does not: a tap opens the note and presses the label at once.
    document.addEventListener('mousedown', event => {
        if (!box || box.contains(event.target)) return;
        if (anchor && anchor.contains(event.target)) return;
        hide();
    });
    document.addEventListener('htmx:beforeSwap', hide);
})();
