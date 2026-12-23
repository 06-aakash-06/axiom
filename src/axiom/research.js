'use strict';

const byId = id => document.getElementById(id);
const statusRegion = byId('research-status');
const resultRegion = byId('research-result');
let generation = 0;
let busy = false;
let exportUrl;

function clearResult() {
    if (exportUrl) URL.revokeObjectURL(exportUrl);
    exportUrl = undefined;
    resultRegion.replaceChildren();
}

function element(tag, value, parent) {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = value;
    if (parent) parent.append(node);
    return node;
}

async function request(url, payload) {
    const response = await fetch(url, payload ? {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Axiom-Research': '1'},
        body: JSON.stringify(payload),
    } : {});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Request failed');
    return data;
}

function setBusy(value) {
    busy = value;
    byId('run-question').disabled = value;
    byId('model-question').disabled = value;
}

function disclosure(parent, label, value) {
    const details = element('details', undefined, parent);
    element('summary', label, details);
    element('pre', JSON.stringify(value, null, 2), details);
}

function renderChart(parent, rows) {
    if (rows.length < 3 || rows.some(row => row.series.unit !== rows[0].series.unit ||
        row.series.code !== rows[0].series.code || row.series.geography !== rows[0].series.geography ||
        row.capture_id !== rows[0].capture_id)) return;
    const canvas = element('canvas', undefined, parent);
    canvas.width = 720;
    canvas.height = 200;
    canvas.setAttribute('aria-label', 'Chart of verified observations. Exact values appear in the following table.');
    canvas.setAttribute('role', 'img');
    const ctx = canvas.getContext('2d');
    const values = rows.map(row => row.numeric);
    const low = Math.min(...values);
    const high = Math.max(...values);
    const span = high - low || 1;
    const left = 72;
    const bottom = 160;
    ctx.font = '13px system-ui';
    ctx.fillStyle = '#263747';
    ctx.fillText(rows[0].series.unit, 12, 18);
    ctx.fillText(high.toPrecision(5), 8, 43);
    ctx.fillText(low.toPrecision(5), 8, bottom);
    ctx.fillText(rows[0].period, left, 184);
    ctx.textAlign = 'right';
    ctx.fillText(rows.at(-1).period, 704, 184);
    ctx.strokeStyle = '#176b79';
    ctx.lineWidth = 2;
    ctx.beginPath();
    values.forEach((value, index) => {
        const x = left + 630 * index / (values.length - 1);
        const y = bottom - 120 * (value - low) / span;
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    ctx.stroke();
}

function renderAssociation(parent, calculation, job) {
    const pairs = calculation?.pairs;
    if (!pairs?.length) return;
    const ratio = value => {
        const [numerator, denominator = 1] = value.split('/');
        return 100 * Number(numerator) / Number(denominator);
    };
    const points = pairs.map(([period, , x, y]) => ({period, x: ratio(x), y: ratio(y)}));
    const plan = job.events.find(event => event.stage === 'Plan validated').detail;
    const [left, right] = plan.operands;
    const canvas = element('canvas', undefined, parent);
    canvas.width = 720;
    canvas.height = 310;
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', 'Scatterplot of paired monthly percentage changes. Exact changes are available under Calculation.');
    const ctx = canvas.getContext('2d');
    const minimum = key => Math.min(0, ...points.map(point => point[key]));
    const maximum = key => Math.max(0, ...points.map(point => point[key]));
    const x = value => 73 + 610 * (value - minimum('x')) / (maximum('x') - minimum('x'));
    const y = value => 254 - 214 * (value - minimum('y')) / (maximum('y') - minimum('y'));
    ctx.font = '14px system-ui';
    ctx.fillStyle = '#263747';
    ctx.fillText(`${right.dataset} ${right.label} monthly change (%)`, 74, 23);
    ctx.fillText(`${left.dataset} ${left.label} monthly change (%)`, 74, 300);
    ctx.font = '12px system-ui';
    ctx.fillText(`${maximum('y').toFixed(1)}%`, 16, 45);
    ctx.fillText(`${minimum('y').toFixed(1)}%`, 16, 254);
    ctx.fillText(`${minimum('x').toFixed(1)}%`, 73, 275);
    ctx.textAlign = 'right';
    ctx.fillText(`${maximum('x').toFixed(1)}%`, 685, 275);
    ctx.strokeStyle = '#b7c8ce';
    ctx.beginPath();
    ctx.moveTo(73, y(0));
    ctx.lineTo(683, y(0));
    ctx.moveTo(x(0), 40);
    ctx.lineTo(x(0), 254);
    ctx.stroke();
    for (const point of points) {
        const excluded = point.period === calculation.sensitivity?.excluded_month;
        ctx.fillStyle = excluded ? '#b65336' : '#176b79';
        ctx.beginPath();
        ctx.arc(x(point.x), y(point.y), excluded ? 6 : 4, 0, 2 * Math.PI);
        ctx.fill();
    }
}

function render(job) {
    const outcome = job.result;
    clearResult();
    resultRegion.dataset.outcome = job.status;
    element('h2', job.status === 'answered' ? 'Answer' : job.status.replaceAll('_', ' '), resultRegion);
    element('p', outcome.answer, resultRegion);
    element('p', `${job.elapsed_ms} ms · ${job.model_calls} model call(s) · ${job.mode}`, resultRegion);
    if (outcome.proposal) {
        element('p', outcome.proposal, resultRegion);
        const button = element('button', 'Confirm and execute', resultRegion);
        button.addEventListener('click', () => run({mode: 'confirm', id: job.id}));
    }
    renderAssociation(resultRegion, outcome.calculation, job);
    if (outcome.choices?.length) disclosure(resultRegion, 'Candidate native scopes', outcome.choices);
    if (outcome.observations?.length) {
        renderChart(resultRegion, outcome.observations);
        const scroll = element('div', undefined, resultRegion);
        scroll.className = 'observations';
        const table = element('table', undefined, scroll);
        const header = element('tr', undefined, element('thead', undefined, table));
        for (const heading of ['Series', 'Geography', 'Period', 'Value', 'Verification']) {
            element('th', heading, header);
        }
        const body = element('tbody', undefined, table);
        for (const row of outcome.observations) {
            const tr = element('tr', undefined, body);
            for (const field of [row.series.label, row.series.area.path.join(' / '), row.period,
                `${row.numeric.toLocaleString(undefined, {maximumFractionDigits: 10})} ${row.series.unit}`, row.verification]) {
                element('td', field, tr);
            }
        }
        disclosure(resultRegion, 'Source receipts and exact observations', outcome.observations);
    }
    if (outcome.unresolved?.length) disclosure(resultRegion, 'Unresolved evidence obligations', outcome.unresolved);
    if (outcome.plan_v1) disclosure(resultRegion, 'Validated plan and assumptions', outcome.plan_v1);
    if (outcome.rows?.length) disclosure(resultRegion, 'Analytical results', outcome.rows);
    if (outcome.coverage) disclosure(resultRegion, 'Coverage', outcome.coverage);
    if (outcome.receipts?.length) disclosure(resultRegion, 'Source provenance and verification', outcome.receipts);
    if (outcome.citations?.length) disclosure(resultRegion, 'External source passages and dates', outcome.citations);
    if (outcome.sql) disclosure(resultRegion, 'SQL and parameters', outcome.sql);
    if (outcome.warnings?.length) disclosure(resultRegion, 'Warnings', outcome.warnings);
    if (outcome.calculation) disclosure(resultRegion, 'Calculation', outcome.calculation);
    if (outcome.accounting) disclosure(resultRegion, 'Accounting verification trace', outcome.accounting);
    disclosure(resultRegion, 'Technical execution trace', job.events);
    const exportLink = element('a', 'Export investigation JSON', resultRegion);
    exportUrl = URL.createObjectURL(new Blob([JSON.stringify(job, null, 2)], {type: 'application/json'}));
    exportLink.href = exportUrl;
    exportLink.download = `axiom-${job.id}.json`;
}

async function run(payload) {
    if (busy) return;
    const current = ++generation;
    setBusy(true);
    clearResult();
    delete resultRegion.dataset.outcome;
    statusRegion.textContent = 'Submitting research job…';
    try {
        const {id} = await request('/research/jobs', payload);
        for (;;) {
            const job = await request(`/research/jobs?id=${id}`);
            if (current !== generation) return;
            const latest = job.events.at(-1);
            statusRegion.textContent = latest
                ? `${latest.stage} · ${latest.elapsed_ms} ms · ${job.events.length} execution events`
                : 'Waiting for first execution event…';
            if (job.status !== 'running') {
                render(job);
                break;
            }
            await new Promise(resolve => setTimeout(resolve, 250));
        }
    } catch (error) {
        if (current === generation) statusRegion.textContent = error.message;
    } finally {
        if (current === generation) setBusy(false);
    }
}

byId('examples').addEventListener('change', event => {
    if (event.target.value) byId('question').value = event.target.value;
});
byId('research-form').addEventListener('submit', event => {
    event.preventDefault();
    run({mode: 'natural', question: byId('question').value});
});
byId('model-question').addEventListener('click', () => {
    if (byId('research-form').reportValidity()) run({mode: 'model', question: byId('question').value});
});
byId('research-form').addEventListener('reset', () => {
    generation++;
    statusRegion.textContent = busy ? 'The previous job can still finish in the background.' : '';
    setBusy(false);
    clearResult();
    delete resultRegion.dataset.outcome;
    byId('examples').value = '';
});
byId('two-series').addEventListener('change', event => {
    byId('operand-2').hidden = !event.target.checked;
    byId('operand-2').querySelector('.series').required = event.target.checked;
});
for (const operand of document.querySelectorAll('.operand')) {
    operand.querySelector('.dataset').addEventListener('change', () => operand.querySelector('.series').replaceChildren());
    operand.querySelector('.search-series').addEventListener('click', async () => {
        const params = new URLSearchParams({dataset: operand.querySelector('.dataset').value,
            search: operand.querySelector('.search').value});
        const select = operand.querySelector('.series');
        select.replaceChildren();
        try {
            const data = await request(`/research/catalogue?${params}`);
            element('option', 'Select a native series', select).value = '';
            for (const row of data.series) {
                const option = element('option',
                    `${row.label} · ${row.area.path.join('/')} · ${row.population} · ${row.measure} · ${row.frequency} · ${row.unit} · ${row.native_edition} · ${row.capture.slice(0, 20)}`,
                    select);
                option.value = JSON.stringify({dataset: row.dataset, series_id: row.series_id, capture: row.capture});
            }
            statusRegion.textContent = data.more ? 'Showing 60 series. Refine the native label or code.' :
                `${data.series.length} native series found.`;
        } catch (error) {
            statusRegion.textContent = error.message;
        }
    });
}
byId('structured-form').addEventListener('submit', event => {
    event.preventDefault();
    const selectors = [...document.querySelectorAll('.operand:not([hidden]) .series')];
    if (selectors.some(select => !select.value)) {
        statusRegion.textContent = 'Find and select a native series for each operand.';
        return;
    }
    run({mode: 'structured', question: byId('question').value || 'Structured investigation',
        plan: {operation: byId('operation').value, operands: selectors.map(select => JSON.parse(select.value)),
            periods: [byId('start-period').value.trim(), byId('end-period').value.trim()].filter(Boolean)}});
});
