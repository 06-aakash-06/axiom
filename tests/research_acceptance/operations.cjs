/* Exercise structured selection, real model confirmation, and local API validation. */
const { chromium } = require(process.env.AXIOM_PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

async function capture(page, directory, name) {
    await page.locator('#research-result[data-outcome]').waitFor({timeout:90000});
    const download = page.waitForEvent('download');
    await page.getByRole('link', {name:'Export investigation JSON'}).click();
    const file = path.join(directory, name + '.json');
    await (await download).saveAs(file);
    return JSON.parse(fs.readFileSync(file));
}

async function main() {
    const [base, directory, mode] = process.argv.slice(2);
    if (!base || !directory) throw new Error('Expected app URL and private output directory.');
    fs.mkdirSync(directory, {recursive:true});
    const browser = await chromium.launch({executablePath:process.env.AXIOM_CHROMIUM || undefined});
    const results = [];
    try {
        const page = await browser.newPage({viewport:{width:1440,height:1050}});
        await page.goto(base + '/ask');
        const submit = data => page.request.post(base + '/research/jobs',
            {data, headers:{'X-Axiom-Research':'1'}});
        assert.equal((await submit({mode:'structured', question:'q', plan:{malformed:true}, extra:1})).status(), 400);
        results.push('Malformed request rejected by the local API.');
        await page.locator('#question').fill('What was PPAC diesel on 2026-11-05?');
        await page.getByRole('button', {name:'Run live question', exact:true}).click();
        const ambiguous = await capture(page, directory, 'ambiguous');
        assert.equal(ambiguous.status, 'clarification');
        await page.getByText('Structured scope selection').click();
        const operand = page.locator('#operand-1');
        await operand.locator('.dataset').selectOption('ppac');
        await operand.locator('.search').fill('diesel');
        await operand.getByRole('button', {name:'Find series'}).click();
        const option = operand.locator('.series option').filter({hasText:/India\/Chennai.*daily/});
        await option.waitFor({state:'attached'});
        await operand.locator('.series').selectOption(await option.getAttribute('value'));
        await page.locator('#start-period').fill('2026-11-05');
        await page.getByRole('button', {name:'Run selected scope'}).click();
        const fallback = await capture(page, directory, 'structured');
        assert.equal(fallback.mode, 'structured');
        assert.equal(fallback.status, 'answered');
        assert.equal(fallback.result.observations[0].series.geography, 'Chennai');
        results.push('Structured scope independently returned a verified Chennai diesel observation.');
        await page.getByRole('button', {name:'New question', exact:true}).click();
        await page.locator('#question').fill('What was the DES #86 Carrot price in Kerala in October 2026?');
        await page.getByRole('button', {name:'Ask local model to interpret'}).click();
        const model = await capture(page, directory, 'model');
        const unavailable = model.events.some(event => event.stage === 'Model unavailable');
        if (mode === 'offline') {
            assert.equal(model.status, 'clarification');
            assert.equal(unavailable, true);
            results.push('Unavailable model recorded a measured call failure and retained structured fallback.');
        } else {
            assert.equal(unavailable, false);
            assert.equal(model.model_calls, 1);
            assert.equal(model.status, 'confirmation');
            await page.screenshot({path:path.join(directory, 'model-confirmation.png'), fullPage:true});
            await page.getByRole('button', {name:'Confirm and execute'}).click();
            const confirmed = await capture(page, directory, 'model-confirmed');
            assert.equal(confirmed.status, 'answered');
            assert.equal(confirmed.result.observations[0].series.dataset, 'kerala_des');
            assert.equal(confirmed.result.observations[0].series.label, 'Carrot (Kg.)');
            assert.equal(confirmed.result.observations[0].numeric, 56.06);
            results.push('One live Qwen proposal required confirmation and executed with verified scope and value.');
        }
    } finally {
        fs.writeFileSync(path.join(directory, 'operational-checks.json'), JSON.stringify(results, null, 2));
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
