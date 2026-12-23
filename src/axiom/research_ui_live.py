"""Browser surface for the generalized research pipeline."""
from html import escape

from src.axiom.research_workspace import Operation
from src.axiom.evaluator_ui import page_frame

EXAMPLES = {
    'MoSPI CPI': {
        'Point lookup': 'What was CPI Transport for All India Combined Current in October 2026?',
        'Published inflation': 'What was CPI Transport inflation for All India Combined Current in October 2026?',
        'Inflation accounting': 'Decompose CPI Transport inflation for All India Combined Current from September 2026 to October 2026.',
    },
    'OEA WPI': {
        'Point lookup': 'What was WPI All Commodities in October 2026?',
        'Period comparison': 'Compare WPI Wheat from January 2026 to October 2026.',
    },
    'PPAC retail fuel': {
        'Geography comparison': 'Compare PPAC petrol prices in Delhi and Chennai on 2026-11-05.',
    },
    'Kerala Market Intelligence #85': {
        'Point lookup': 'What was the DES #85 price of Arecanut Ripe in Chengannur in October 2026?',
    },
    'Kerala Statewide Essential Prices #86': {
        'Time series': 'Show DES #86 Carrot prices from January 2026 to June 2026.',
        'Descriptive statistics': 'Show the mean DES #86 Tomato prices from January 2026 to June 2026.',
        'Sensitivity': 'Sensitivity of the correlation between CPI Carrot and DES #86 Carrot monthly changes in Kerala Combined Current from January 2025 to October 2026.',
    },
    'Kerala Agricultural Statistics': {
        'Crop-year lookup': 'What was Kerala coconut production in Agricultural Statistics 2024-25?',
    },
}


def page(catalogue, *, cpi_only=False):
    visible_examples = {'MoSPI CPI': EXAMPLES['MoSPI CPI']} if cpi_only else EXAMPLES
    option_groups = []
    for group, questions in visible_examples.items():
        options = ''.join(f'<option value="{escape(question)}">{escape(operation)}</option>'
                          for operation, question in questions.items())
        option_groups.append(f'<optgroup label="{escape(group)}">{options}</optgroup>')
    options = ''.join(option_groups)
    operations = ''.join(f'<option value="{op}">{op.replace("_", " ").title()}</option>'
                         for op in Operation if op != Operation.PUBLISHER)
    dataset_choices = (('cpi', 'MoSPI CPI'),) if cpi_only else (
        ('cpi', 'MoSPI CPI'), ('wpi', 'OEA WPI'), ('ppac', 'PPAC retail fuel'),
        ('kerala_market', 'Kerala DES #85'), ('kerala_des', 'Kerala DES #86'),
        ('kerala_agriculture', 'Kerala Agricultural Statistics'))
    datasets = ''.join(f'<option value="{key}">{escape(aliases)}</option>' for key, aliases in dataset_choices)
    visible_ids = {key for key, _ in dataset_choices}
    scope = ''.join(f'<li><a href="{escape(info.source_url)}">{escape(info.id)}</a> '
                    f'{escape(info.grain)} · {"capture available" if info.available else "capture unavailable"}</li>'
                    for info in catalogue.datasets() if info.id in visible_ids)
    mode = ("Hosted CPI mode · MoSPI CPI · model availability depends on provider quota."
            if cpi_only else "Full mode · supported scope depends on installed publisher captures.")
    return page_frame('/ask', 'Live Workspace', f'''
<link rel="stylesheet" href="/research.css">
<p class="eval-mode">{mode}</p>
<section class="research-form">
  <label for="examples">Example questions</label>
  <select id="examples"><option value="">Choose an example…</option>{options}</select>
  <form id="research-form">
    <label for="question">Research question</label>
    <textarea id="question" required maxlength="600" rows="3"
      placeholder="Ask about an economic series, its scope and period."></textarea>
    <div class="research-actions">
      <button type="submit" id="run-question">Run live question</button>
      <button type="button" id="model-question">Review model interpretation</button>
      <button type="reset" id="reset-question">New question</button>
    </div>
  </form>
  <details id="supported-scope"><summary>Supported datasets and operations</summary><ul>{scope}</ul>
  <p>Point values, verified history, compatible comparisons, percent change, CPI inflation, WPI
  year-over-year inflation, descriptive statistics, monthly association and sensitivity, CPI accounting
  and publisher lookup. Up to two series and 60 periods per investigation.</p></details>
  <details id="structured"><summary>Structured scope selection</summary>
    <form id="structured-form">
      <label for="operation">Operation</label><select id="operation">{operations}</select>
      <div class="operand" id="operand-1"><label>First dataset <select class="dataset">{datasets}</select></label>
        <label>Native label or code <input class="search"></label>
        <button class="search-series" type="button">Find series</button>
        <label>Series and capture <select class="series" required></select></label>
      </div>
      <label><input id="two-series" type="checkbox"> Add second series</label>
      <div class="operand" id="operand-2" hidden><label>Second dataset <select class="dataset">{datasets}</select></label>
        <label>Native label or code <input class="search"></label>
        <button class="search-series" type="button">Find series</button>
        <label>Series and capture <select class="series"></select></label>
      </div>
      <label>Period or start <input id="start-period" required placeholder="YYYY-MM"></label>
      <label>End period <input id="end-period" placeholder="YYYY-MM"></label>
      <button type="submit">Run selected scope</button>
    </form>
  </details>
</section>
<section id="research-status" aria-live="polite"></section>
<section id="research-result"></section>
<noscript>JavaScript is required for live research jobs and progress.</noscript>
<script src="/research.js" defer></script>''', kicker='Independent research',
        lead='Ask a new question, review its proposed scope, or select a structured request. The workspace executes against the configured publisher captures.')
