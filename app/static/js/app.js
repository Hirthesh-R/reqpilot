const API = '/api';
const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const SPEAKER_COLOURS = ['#38bdf8', '#f472b6', '#a78bfa', '#34d399', '#fbbf24', '#fb923c'];

const state = {
    meetings: [],
    meeting: null,        // detail with lines
    extraction: null,     // latest extraction or null
    filter: 'ALL',
    lineFilter: null,     // a line number when the user clicked a transcript line
    focusId: null,
    editingId: null,
    extracting: false,
};

const $ = (id) => document.getElementById(id);

// ---------- Helpers ----------

function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

async function api(path, options = {}) {
    const res = await fetch(API + path, {
        headers: options.body ? { 'Content-Type': 'application/json' } : {},
        ...options,
    });
    if (res.status === 204) return null;
    const body = await res.json().catch(() => null);
    if (!res.ok) {
        let message = 'Request failed (' + res.status + ')';
        if (body && typeof body.detail === 'string') message = body.detail;
        else if (body && Array.isArray(body.detail) && body.detail[0]) message = body.detail[0].msg;
        const err = new Error(message);
        err.status = res.status;
        throw err;
    }
    return body;
}

function toast(message, type = 'info', life = 4200) {
    const el = document.createElement('div');
    el.className = 'toast ' + type;
    el.textContent = message;
    $('toasts').appendChild(el);
    setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 300); }, life);
}

function countUp(el, to, suffix = '', duration = 700) {
    const from = Number(el.dataset.value || 0);
    el.dataset.value = to;
    if (REDUCED || from === to) { el.textContent = to + suffix; return; }
    const start = performance.now();
    const tick = (now) => {
        const t = Math.min(1, (now - start) / duration);
        const v = Math.round(from + (to - from) * (1 - Math.pow(1 - t, 3)));
        el.textContent = v + suffix;
        if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

function normalise(text) {
    return String(text).toLowerCase().replace(/[‘’']/g, '').replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();
}

/** Wraps the quote inside the line text in <mark>, matching like the server (case and punctuation ignored). */
function markQuote(text, quote, cls = '') {
    const target = normalise(quote);
    if (!target) return esc(text);
    // Map each normalised character back to its position in the original text.
    let norm = '';
    const map = [];
    let lastSpace = true;
    for (let i = 0; i < text.length; i++) {
        let ch = text[i].toLowerCase();
        if (ch === "'" || ch === '‘' || ch === '’') continue;
        if (!/[a-z0-9]/.test(ch)) ch = ' ';
        if (ch === ' ' && lastSpace) continue;
        norm += ch;
        map.push(i);
        lastSpace = ch === ' ';
    }
    const at = norm.indexOf(target);
    if (at < 0) return esc(text);
    const start = map[at];
    const end = map[at + target.length - 1] + 1;
    return esc(text.slice(0, start)) + '<mark class="' + cls + '">' + esc(text.slice(start, end)) + '</mark>' + esc(text.slice(end));
}

// ---------- Health ----------

async function loadHealth() {
    try {
        const h = await api('/health');
        $('status').className = 'status ' + (h.gemini_configured ? 'on' : 'off');
        $('statusText').textContent = h.gemini_configured ? 'Gemini connected' : 'Gemini key missing';
    } catch (e) {
        $('status').className = 'status off';
        $('statusText').textContent = 'Server offline';
    }
}

// ---------- Meetings ----------

async function loadMeetings() {
    state.meetings = await api('/meetings');
    renderMeetings();
}

function renderMeetings() {
    const list = $('meetings');
    if (!state.meetings.length) {
        list.innerHTML = '<li class="empty-side">No meetings yet.</li>';
        return;
    }
    list.innerHTML = state.meetings.map((m, i) =>
        '<li><button class="meeting-link' + (state.meeting && state.meeting.id === m.id ? ' active' : '') +
        '" data-id="' + m.id + '" style="animation-delay:' + (i * 40) + 'ms">' +
        '<b>' + esc(m.title) + '</b><small>' + esc(m.client || 'No client') + ' · ' + m.line_count + ' lines</small></button></li>'
    ).join('');
}

async function openMeeting(id) {
    state.filter = 'ALL';
    state.lineFilter = null;
    state.focusId = null;
    state.editingId = null;
    state.meeting = await api('/meetings/' + id);
    try {
        state.extraction = await api('/meetings/' + id + '/extraction');
    } catch (e) {
        if (e.status !== 404) throw e;
        state.extraction = null;
    }
    $('welcome').hidden = true;
    $('meeting').hidden = false;
    renderMeetings();
    renderMeetingHead();
    renderTranscript();
    renderKpis();
    renderFilters();
    renderItems(true);
}

function speakerColour(name) {
    const speakers = state.meeting ? state.meeting.speakers : [];
    const i = speakers.indexOf(name);
    return SPEAKER_COLOURS[(i < 0 ? 0 : i) % SPEAKER_COLOURS.length];
}

function renderMeetingHead() {
    const m = state.meeting;
    $('exportBtn').disabled = !state.extraction;
    toggleExportMenu(false);
    $('mTitle').textContent = m.title;
    const parts = [];
    if (m.client) parts.push(esc(m.client));
    if (m.meeting_date) parts.push(esc(m.meeting_date));
    parts.push(m.line_count + ' lines');
    $('mMeta').innerHTML = parts.join(' · ') + ' · ' +
        m.speakers.map((s) => '<span class="spk-chip" style="--c:' + speakerColour(s) + '">' + esc(s) + '</span>').join('');
    $('extractLabel').textContent = state.extraction ? 'Re-run extraction' : 'Extract with Gemini';
}

// ---------- Transcript ----------

function citedLines() {
    const cited = new Set();
    if (!state.extraction) return cited;
    state.extraction.items.forEach((i) => i.evidence.forEach((e) => { if (e.matched_line) cited.add(e.matched_line); }));
    return cited;
}

function renderTranscript() {
    const cited = citedLines();
    const missed = new Set((state.extraction ? state.extraction.possibly_missed : []).map((m) => m.line_no));
    $('transcript').innerHTML = state.meeting.lines.map((l, i) =>
        '<div class="tline' + (cited.has(l.line_no) ? ' cited' : '') + (missed.has(l.line_no) ? ' missed' : '') +
        (state.lineFilter === l.line_no ? ' selected' : '') + '" id="L' + l.line_no + '" data-line="' + l.line_no + '" style="--i:' + Math.min(i, 40) + '">' +
        '<span class="ln">' + l.line_no + '</span><div>' +
        (l.speaker ? '<span class="spk-chip" style="--c:' + speakerColour(l.speaker) + '">' + esc(l.speaker) + '</span><br>' : '') +
        '<span class="txt">' + esc(l.text) + '</span></div></div>'
    ).join('');
}

function clearHighlights() {
    document.querySelectorAll('.tline.hit').forEach((el) => {
        el.classList.remove('hit');
        const line = state.meeting.lines.find((l) => l.line_no === Number(el.dataset.line));
        el.querySelector('.txt').innerHTML = esc(line.text);
    });
}

function highlight(pairs, cls = '') {
    // pairs: [{line, quote}]
    clearHighlights();
    let first = null;
    pairs.forEach(({ line, quote }) => {
        const el = $('L' + line);
        if (!el) return;
        const data = state.meeting.lines.find((l) => l.line_no === line);
        el.querySelector('.txt').innerHTML = quote ? markQuote(data.text, quote, cls) : esc(data.text);
        el.classList.remove('hit');
        void el.offsetWidth;
        el.classList.add('hit');
        if (!first) first = el;
    });
    if (first) {
        const box = $('transcript');
        box.scrollTo({ top: first.offsetTop - box.clientHeight / 3, behavior: REDUCED ? 'auto' : 'smooth' });
    }
}

// ---------- KPIs ----------

function renderKpis() {
    const x = state.extraction;
    $('kpis').hidden = !x;
    if (!x) return;
    const s = x.summary;
    const total = x.items.length;
    countUp($('kReq'), s.requirements);
    countUp($('kStory'), s.user_stories);
    countUp($('kVer'), total ? Math.round((s.verified / total) * 100) : 0, '%');
    countUp($('kWarn'), s.quality_warnings);
    countUp($('kMiss'), s.possibly_missed);
    const reviewed = s.approved + s.rejected;
    $('kRev').textContent = reviewed + '/' + total;
    $('ringFg').style.strokeDashoffset = String(113.1 * (1 - (total ? reviewed / total : 0)));
}

// ---------- Filters + items ----------

const FILTERS = [
    ['ALL', 'All'], ['REQUIREMENT', 'Requirements'], ['USER_STORY', 'Stories'],
    ['OPEN_QUESTION', 'Questions'], ['OUT_OF_SCOPE', 'Out of scope'], ['ATTENTION', 'Needs attention'],
];

function needsAttention(item) {
    return item.verification !== 'VERIFIED' || item.issues.some((i) => i.severity === 'WARNING');
}

function renderFilters() {
    const x = state.extraction;
    if (!x) { $('filters').innerHTML = ''; return; }
    const counts = {
        ALL: x.items.length,
        ATTENTION: x.items.filter(needsAttention).length + x.possibly_missed.length,
    };
    x.items.forEach((i) => { counts[i.kind] = (counts[i.kind] || 0) + 1; });
    $('filters').innerHTML = FILTERS.map(([key, label]) =>
        '<button role="tab" class="' + (key === 'ATTENTION' ? 'attn' : '') + '" data-filter="' + key + '" aria-selected="' + (state.filter === key) + '">' +
        label + '<span>' + (counts[key] || 0) + '</span></button>'
    ).join('');
}

function visibleItems() {
    let items = state.extraction.items;
    if (state.lineFilter) {
        items = items.filter((i) => i.evidence.some((e) => e.matched_line === state.lineFilter));
    } else if (state.filter === 'ATTENTION') {
        items = items.filter(needsAttention);
    } else if (state.filter !== 'ALL') {
        items = items.filter((i) => i.kind === state.filter);
    }
    return items;
}

const TYPE_LABEL = { FUNCTIONAL: 'Functional', NON_FUNCTIONAL: 'Non-functional', CONSTRAINT: 'Constraint' };
const KIND_LABEL = { USER_STORY: 'User story', OPEN_QUESTION: 'Open question', OUT_OF_SCOPE: 'Out of scope' };
const VER_LABEL = { VERIFIED: '✓ Verified', PARTIAL: '◐ Partly verified', UNVERIFIED: '✕ Unverified' };

function itemText(item) {
    return item.kind === 'USER_STORY' ? item.content.story : item.content.text;
}

function stripHtml(item, i, animate) {
    const c = item.content;
    const classes = ['strip', 'k-' + item.kind, c.type ? 't-' + c.type : '', item.review_status,
        state.focusId === item.id ? 'focus' : ''].join(' ');
    let chips = '<span class="ref">' + esc(item.ref) + '</span>';
    chips += '<span class="chip">' + esc(c.type ? TYPE_LABEL[c.type] : KIND_LABEL[item.kind]) + '</span>';
    if (c.priority) chips += '<span class="chip ' + esc(c.priority) + '">' + esc(c.priority) + '</span>';
    chips += '<span class="chip ' + item.verification + '">' + VER_LABEL[item.verification] + '</span>';
    if (c.edited) chips += '<span class="chip edited">Edited</span>';

    const actions = '<div class="s-actions">' +
        '<button class="icon-btn" data-act="edit" title="Edit wording" aria-label="Edit"><svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/></svg></button>' +
        '<button class="icon-btn approve' + (item.review_status === 'APPROVED' ? ' on' : '') + '" data-act="approve" title="Approve" aria-label="Approve"><svg viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg></button>' +
        '<button class="icon-btn reject' + (item.review_status === 'REJECTED' ? ' on' : '') + '" data-act="reject" title="Reject" aria-label="Reject"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button>' +
        '</div>';

    let body;
    if (state.editingId === item.id) {
        body = '<div class="edit-box"><textarea id="editText">' + esc(itemText(item)) + '</textarea>' +
            '<div class="edit-actions"><button class="btn ghost" data-act="cancel">Cancel</button>' +
            '<button class="btn primary" data-act="save">Save</button></div></div>';
    } else {
        body = '<p class="s-text">' + esc(itemText(item)) + '</p>';
        if (item.kind === 'USER_STORY' && c.acceptance_criteria && c.acceptance_criteria.length) {
            body += '<ul class="criteria">' + c.acceptance_criteria.map((a) =>
                '<li><b>Given</b>' + esc(a.given) + ' <b>when</b>' + esc(a.when) + ' <b>then</b>' + esc(a.then) + '</li>').join('') + '</ul>';
        }
    }

    const issues = item.issues.length
        ? '<div class="issues">' + item.issues.map((x) => '<div class="issue ' + x.severity + '">' + (x.severity === 'WARNING' ? '⚠ ' : 'ℹ ') + esc(x.message) + '</div>').join('') + '</div>'
        : '';

    const evidence = '<div class="evidence">Source' + item.evidence.map((e, k) =>
        '<button class="ev ' + e.status + '" data-ev="' + k + '" title="' + esc(e.quote) + (e.status === 'RELOCATED' ? ' (AI cited L' + e.line + ', found on L' + e.matched_line + ')' : '') + '">L' +
        (e.matched_line || e.line) + '</button>').join('') +
        (c.requirement_refs && c.requirement_refs.length ? ' · Covers <span class="links">' + c.requirement_refs.map((r) => '<button data-ref="' + esc(r) + '">' + esc(r) + '</button>').join('') + '</span>' : '') +
        '</div>';

    return '<article class="' + classes + '" data-id="' + item.id + '" style="' + (animate ? '--i:' + Math.min(i, 20) : 'animation:none') + '">' +
        '<div class="s-head">' + chips + actions + '</div>' + body + issues + evidence + '</article>';
}

function missedHtml(m, i) {
    return '<div class="missed-card" data-missed-line="' + m.line_no + '" data-sentence="' + esc(m.sentence) + '" style="--i:' + i + '">' +
        '<div class="s-head"><span class="chip">Possibly missed · L' + m.line_no + '</span>' +
        (m.speaker ? '<span class="spk-chip" style="--c:' + speakerColour(m.speaker) + '">' + esc(m.speaker) + '</span>' : '') + '</div>' +
        '<p class="s-text">“' + esc(m.sentence) + '”</p>' +
        '<div class="evidence">No item quotes this sentence, but it contains: ' + m.signals.map(esc).join(', ') + '</div></div>';
}

function renderItems(animate = false) {
    const box = $('items');
    const x = state.extraction;

    if (state.extracting) return;

    if (!x) {
        box.innerHTML = '<div class="empty"><div class="radar" aria-hidden="true"><span class="sweep"></span></div>' +
            '<h4>Not extracted yet</h4><p>Click <b>Extract with Gemini</b>. Every requirement and story will quote the transcript line it came from.</p></div>';
        $('lineFilter').hidden = true;
        return;
    }

    if (state.lineFilter) {
        $('lineFilter').hidden = false;
        $('lineFilter').innerHTML = '<span>Showing items that come from line ' + state.lineFilter + '</span><button data-act="clear-line">✕ Clear</button>';
    } else {
        $('lineFilter').hidden = true;
    }

    const items = visibleItems();
    let html = items.map((item, i) => stripHtml(item, i, animate)).join('');
    if (!state.lineFilter && (state.filter === 'ATTENTION' || state.filter === 'ALL')) {
        html += x.possibly_missed.map((m, i) => missedHtml(m, items.length + i)).join('');
    }
    if (!html) {
        html = '<div class="empty"><h4>Nothing here</h4><p>' +
            (state.lineFilter ? 'No item comes from this line.' : state.filter === 'ATTENTION' ? 'No warnings, no unverified quotes, nothing missed. Clean.' : 'No items of this kind.') + '</p></div>';
    }
    box.innerHTML = html;
}

function replaceItem(updated) {
    const list = state.extraction.items;
    const i = list.findIndex((x) => x.id === updated.id);
    if (i >= 0) list[i] = updated;
    const s = state.extraction.summary;
    s.approved = list.filter((x) => x.review_status === 'APPROVED').length;
    s.rejected = list.filter((x) => x.review_status === 'REJECTED').length;
    s.pending = list.filter((x) => x.review_status === 'PENDING').length;
    s.quality_warnings = list.reduce((n, x) => n + x.issues.filter((y) => y.severity === 'WARNING').length, 0);
}

// ---------- Extraction ----------

const LOADING_STEPS = [
    (n) => 'Reading ' + n + ' transcript lines…',
    () => 'Gemini is extracting requirements and user stories…',
    () => 'Checking every quote against the transcript…',
    () => 'Running quality and coverage checks…',
];

let confirmTimer = null;

function resetExtractButton() {
    clearTimeout(confirmTimer);
    confirmTimer = null;
    $('extractBtn').classList.remove('confirm');
    $('extractLabel').textContent = state.extraction ? 'Re-run extraction' : 'Extract with Gemini';
}

/** Re-running replaces every reviewed item, so it needs a second click when work would be lost. */
function onExtractClick() {
    if (state.extracting || !state.meeting) return;
    const s = state.extraction ? state.extraction.summary : null;
    const reviewed = s ? s.approved + s.rejected : 0;
    const edited = state.extraction ? state.extraction.items.filter((i) => i.content.edited).length : 0;
    if ((reviewed || edited) && !confirmTimer) {
        const parts = [];
        if (reviewed) parts.push(reviewed + ' review' + (reviewed === 1 ? '' : 's'));
        if (edited) parts.push(edited + ' edit' + (edited === 1 ? '' : 's'));
        $('extractBtn').classList.add('confirm');
        $('extractLabel').textContent = 'Click again: replaces ' + parts.join(' and ');
        confirmTimer = setTimeout(resetExtractButton, 4000);
        return;
    }
    resetExtractButton();
    runExtraction();
}

async function runExtraction() {
    if (state.extracting || !state.meeting) return;
    state.extracting = true;
    const btn = $('extractBtn');
    btn.disabled = true;
    btn.classList.add('busy');
    $('extractLabel').textContent = 'Extracting…';
    $('lineFilter').hidden = true;

    let step = 0;
    $('items').innerHTML = '<div class="loading"><div class="radar big" aria-hidden="true"><span class="sweep"></span><b></b><b></b><b></b></div>' +
        '<h4>Scanning the meeting</h4><span class="loading-text" id="loadingText">' + LOADING_STEPS[0](state.meeting.line_count) + '</span>' +
        '<div class="progress"><i></i></div></div>';
    const timer = setInterval(() => {
        step = Math.min(step + 1, LOADING_STEPS.length - 1);
        const el = $('loadingText');
        if (!el) return;
        const fresh = el.cloneNode();
        fresh.textContent = LOADING_STEPS[step](state.meeting.line_count);
        el.replaceWith(fresh);
    }, 2600);

    const started = performance.now();
    try {
        const result = await api('/meetings/' + state.meeting.id + '/extract', { method: 'POST' });
        await wait(Math.max(0, 1500 - (performance.now() - started)));
        state.extraction = result;
        state.filter = 'ALL';
        state.lineFilter = null;
        const s = result.summary;
        const quotes = result.items.length;
        toast('Extracted ' + s.requirements + ' requirements and ' + s.user_stories + ' stories · ' + s.verified + '/' + quotes + ' verified', 'success', 5500);
        flyPlane();
    } catch (e) {
        toast(e.message, 'error', 7000);
    } finally {
        clearInterval(timer);
        state.extracting = false;
        btn.disabled = false;
        btn.classList.remove('busy');
        renderMeetingHead();
        renderTranscript();
        renderKpis();
        renderFilters();
        renderItems(true);
    }
}

function flyPlane() {
    const plane = $('plane');
    plane.classList.remove('fly');
    void plane.getBoundingClientRect();
    plane.classList.add('fly');
}

// ---------- Review actions ----------

async function review(item, status) {
    const next = item.review_status === status ? 'PENDING' : status;
    try {
        const updated = await api('/items/' + item.id, { method: 'PATCH', body: JSON.stringify({ review_status: next }) });
        replaceItem(updated);
        renderKpis();
        renderFilters();
        renderItems(false);
        if (next === 'APPROVED') toast(item.ref + ' approved', 'success', 2200);
        const s = state.extraction.summary;
        if (s.pending === 0 && next !== 'PENDING') { toast('Every item reviewed. Ready to export.', 'success', 5000); flyPlane(); }
    } catch (e) {
        toast(e.message, 'error');
    }
}

async function saveEdit(item) {
    const text = $('editText').value.trim();
    if (text.length < 3) { toast('Write at least a few words', 'error'); return; }
    const hadWarnings = item.issues.filter((x) => x.severity === 'WARNING').length;
    try {
        const updated = await api('/items/' + item.id, { method: 'PATCH', body: JSON.stringify({ text }) });
        state.editingId = null;
        replaceItem(updated);
        renderKpis();
        renderFilters();
        renderItems(false);
        const nowWarnings = updated.issues.filter((x) => x.severity === 'WARNING').length;
        toast(nowWarnings < hadWarnings ? item.ref + ' updated · warning cleared' : item.ref + ' updated', 'success', 3000);
        flash(item.id);
    } catch (e) {
        toast(e.message, 'error');
    }
}

function flash(id) {
    const el = document.querySelector('.strip[data-id="' + id + '"]');
    if (!el) return;
    el.classList.remove('flash');
    void el.offsetWidth;
    el.classList.add('flash');
}

// ---------- Export ----------

function toggleExportMenu(open) {
    const menu = $('exportMenu');
    const show = open === undefined ? menu.hidden : open;
    menu.hidden = !show;
    $('exportBtn').setAttribute('aria-expanded', String(show));
}

async function download(kind) {
    const include = $('approvedOnly').checked ? 'approved' : 'all';
    try {
        const res = await fetch(API + '/meetings/' + state.meeting.id + '/export/' + kind + '?include=' + include);
        if (!res.ok) {
            const body = await res.json().catch(() => ({}));
            throw new Error(body.detail || 'Export failed (' + res.status + ')');
        }
        const blob = await res.blob();
        const name = (res.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/);
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = name ? name[1] : 'requirements';
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 2000);
        toggleExportMenu(false);
        toast('Downloaded ' + a.download, 'success');
        flyPlane();
    } catch (e) {
        toast(e.message, 'error', 6000);
    }
}

// ---------- New meeting modal ----------

function openModal() {
    $('modalBack').hidden = false;
    $('fTitle').focus();
}

function closeModal() {
    $('modalBack').hidden = true;
}

async function loadSampleIntoForm() {
    const s = await api('/samples/clinic');
    $('fTitle').value = s.title;
    $('fClient').value = s.client;
    $('fDate').value = s.meeting_date;
    $('fTranscript').value = s.transcript;
}

async function saveMeeting(event) {
    event.preventDefault();
    const btn = $('saveMeeting');
    btn.disabled = true;
    try {
        const meeting = await api('/meetings', {
            method: 'POST',
            body: JSON.stringify({
                title: $('fTitle').value.trim(),
                client: $('fClient').value.trim() || null,
                meeting_date: $('fDate').value || null,
                transcript: $('fTranscript').value,
            }),
        });
        closeModal();
        $('meetingForm').reset();
        toast('Saved "' + meeting.title + '" · ' + meeting.line_count + ' lines, ' + meeting.speakers.length + ' speakers', 'success');
        await loadMeetings();
        await openMeeting(meeting.id);
    } catch (e) {
        toast(e.message, 'error', 6000);
    } finally {
        btn.disabled = false;
    }
}

// ---------- Events ----------

$('newMeeting').addEventListener('click', openModal);
$('welcomeNew').addEventListener('click', openModal);
$('welcomeSample').addEventListener('click', async () => { openModal(); await loadSampleIntoForm(); });
$('loadSample').addEventListener('click', loadSampleIntoForm);
$('modalClose').addEventListener('click', closeModal);
$('modalBack').addEventListener('click', (e) => { if (e.target === $('modalBack')) closeModal(); });
$('meetingForm').addEventListener('submit', saveMeeting);
$('extractBtn').addEventListener('click', onExtractClick);
$('exportBtn').addEventListener('click', (e) => { e.stopPropagation(); toggleExportMenu(); });
$('exportMenu').addEventListener('click', (e) => {
    e.stopPropagation();
    const b = e.target.closest('[data-export]');
    if (b) download(b.dataset.export);
});
document.addEventListener('click', () => { if (!$('exportMenu').hidden) toggleExportMenu(false); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { closeModal(); toggleExportMenu(false); } });

$('meetings').addEventListener('click', (e) => {
    const link = e.target.closest('.meeting-link');
    if (link) resetExtractButton();
    if (link) openMeeting(Number(link.dataset.id)).catch((err) => toast(err.message, 'error'));
});

$('filters').addEventListener('click', (e) => {
    const b = e.target.closest('[data-filter]');
    if (!b) return;
    state.filter = b.dataset.filter;
    state.lineFilter = null;
    renderTranscript();
    renderFilters();
    renderItems(true);
});

$('lineFilter').addEventListener('click', (e) => {
    if (e.target.closest('[data-act="clear-line"]')) {
        state.lineFilter = null;
        renderTranscript();
        renderItems(true);
    }
});

$('transcript').addEventListener('click', (e) => {
    const line = e.target.closest('.tline');
    if (!line || !state.extraction) return;
    const n = Number(line.dataset.line);
    state.lineFilter = state.lineFilter === n ? null : n;
    state.focusId = null;
    renderTranscript();
    renderItems(true);
});

$('items').addEventListener('click', (e) => {
    const missed = e.target.closest('.missed-card');
    if (missed) {
        highlight([{ line: Number(missed.dataset.missedLine), quote: missed.dataset.sentence }], 'miss');
        return;
    }

    const strip = e.target.closest('.strip');
    if (!strip) return;
    const item = state.extraction.items.find((x) => x.id === Number(strip.dataset.id));
    if (!item) return;

    const act = e.target.closest('[data-act]');
    if (act) {
        const a = act.dataset.act;
        if (a === 'approve') return review(item, 'APPROVED');
        if (a === 'reject') return review(item, 'REJECTED');
        if (a === 'edit') { state.editingId = item.id; renderItems(false); const t = $('editText'); t.focus(); t.setSelectionRange(t.value.length, t.value.length); return; }
        if (a === 'cancel') { state.editingId = null; renderItems(false); return; }
        if (a === 'save') return saveEdit(item);
    }
    if (e.target.closest('textarea')) return;

    const ref = e.target.closest('[data-ref]');
    if (ref) {
        const target = state.extraction.items.find((x) => x.ref === ref.dataset.ref);
        if (target) {
            if (!document.querySelector('.strip[data-id="' + target.id + '"]')) { state.filter = 'ALL'; renderFilters(); renderItems(false); }
            const el = document.querySelector('.strip[data-id="' + target.id + '"]');
            el.scrollIntoView({ behavior: REDUCED ? 'auto' : 'smooth', block: 'center' });
            flash(target.id);
        }
        return;
    }

    const ev = e.target.closest('[data-ev]');
    const evidence = ev ? [item.evidence[Number(ev.dataset.ev)]] : item.evidence;
    state.focusId = item.id;
    document.querySelectorAll('.strip.focus').forEach((s) => s.classList.remove('focus'));
    strip.classList.add('focus');
    highlight(evidence.filter((x) => x.matched_line).map((x) => ({ line: x.matched_line, quote: x.quote })));
});

// ---------- Start ----------

(async function start() {
    await loadHealth();
    try {
        await loadMeetings();
        if (state.meetings.length) await openMeeting(state.meetings[0].id);
    } catch (e) {
        toast(e.message, 'error');
    }
})();
