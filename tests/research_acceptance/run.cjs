/* Browser acceptance runner. Requires the separately installed Playwright test dependency. */
const { chromium } = require(process.env.AXIOM_PLAYWRIGHT_MODULE || 'playwright');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

function grade(test, job) {
    const errors = [];
    const outcome = job.result;
    const target = test.status || 'answered';
    if (job.status !== target) errors.push(`Expected ${target}, got ${job.status}`);
    if (target !== 'answered' || errors.length) return errors;
    const plan = job.events.find(event => event.stage === 'Plan validated')?.detail;
    if (plan?.operation !== test.op) errors.push('Wrong operation');
    if (test.periods && JSON.stringify(plan?.periods) !== JSON.stringify(test.periods)) {
        errors.push('Wrong typed periods');
    }
    if (test.operands) {
        const actual = plan?.operands.map(row => [row.dataset, row.label, row.geography, row.measure]);
        if (JSON.stringify(actual) !== JSON.stringify(test.operands)) errors.push('Wrong native scope or operand order');
    }
    if (test.dataset && (!outcome.datasets?.some(row => row.id === test.dataset) || !outcome.graph_version)) {
        errors.push('Wrong publisher dataset or missing graph version');
    }
    const rows = outcome.observations || [];
    if (test.rows !== undefined && rows.length !== test.rows) errors.push('Wrong number of observations');
    if (test.value !== undefined && Math.abs((rows[0]?.numeric ?? Infinity) - test.value) > 1e-9) {
        errors.push('Point estimate differs from the frozen expected value');
    }
    if (test.op === 'accounting' && outcome.accounting?.status !== 'complete') errors.push('Failed accounting replay');
    if (test.op !== 'publisher' && test.op !== 'accounting' && (!rows.length ||
        rows.some(row => row.verification !== 'publisher_source_replayed' || !row.source.digest ||
            !row.locators.length))) errors.push('Missing publisher replay evidence');
    return errors;
}

async function main() {
    const base = process.argv[2] || 'http://127.0.0.1:8765';
    const directory = process.argv[3];
    if (!directory) throw new Error('Specify an output directory for private evidence.');
    fs.mkdirSync(directory, {recursive:true});
    const fixture = fs.readFileSync(process.argv[4] || path.join(__dirname, 'questions.json'));
    const suite = JSON.parse(fixture);
    const browser = await chromium.launch({executablePath:process.env.AXIOM_CHROMIUM || undefined});
    try {
        const page = await browser.newPage({viewport:{width:1440,height:1050}});
        const faults = [];
        page.on('pageerror', error => faults.push(error.message));
        await page.goto(base + '/ask');
        await page.getByRole('heading', {name:'Research Workspace', exact:true}).waitFor();
        await page.screenshot({path:path.join(directory, 'workspace.png')});
        const scores = [];
        for (const test of suite) {
            const start = Date.now();
            try {
                await page.locator('#question').fill(test.q);
                await page.getByRole('button', {name:'Run live question', exact:true}).click();
                await page.locator('#research-result[data-outcome]').waitFor({timeout:120000});
                const download = page.waitForEvent('download');
                await page.getByRole('link', {name:'Export investigation JSON'}).click();
                const file = path.join(directory, test.id + '.json');
                await (await download).saveAs(file);
                const job = JSON.parse(fs.readFileSync(file));
                const errors = grade(test, job);
                scores.push({id:test.id, question:test.q, expected:test.status || 'answered',
                    observed:job.status, passed:!errors.length, errors, browser_ms:Date.now()-start,
                    server_ms:job.elapsed_ms, answer:job.result.answer});
                if (['C07','M01','X02'].includes(test.id)) {
                    await page.screenshot({path:path.join(directory, test.id + '.png'), fullPage:true});
                }
                await page.getByRole('button', {name:'New question', exact:true}).click();
            } catch (error) {
                scores.push({id:test.id, question:test.q, expected:test.status || 'answered', observed:'browser_error',
                    passed:false, errors:[error.message]});
                await page.goto(base + '/ask');
            }
            fs.writeFileSync(path.join(directory, 'scores.json'), JSON.stringify({
                fixture_sha256:createHash('sha256').update(fixture).digest('hex'), browser:browser.version(),
                faults, scores,
            }, null, 2));
        }
        await page.goto(base + '/demo?stage=findings');
        await page.screenshot({path:path.join(directory, 'transport-recorded.png'), fullPage:true});
        console.log(JSON.stringify({total:scores.length, passed:scores.filter(row => row.passed).length,
            answered:scores.filter(row => row.observed === 'answered').length, browser_errors:faults}, null, 2));
    } finally {
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
