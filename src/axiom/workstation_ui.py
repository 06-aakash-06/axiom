"""Presentation primitives for the local economic research workstation."""

from html import escape
import json
from pathlib import Path

from src.axiom.investigation_agent import encode


STYLES = Path(__file__).with_name("workstation.css").read_text(encoding="utf-8")
WORKSPACES = {
    "Ask": (("/ask", "Ask a question"),),
    "Overview": (("/", "Overview"),),
    "Demo": (("/demo", "Demo"),),
    "Live Demo": (("/live", "Live Demo"),),
    "Explore": (("/explore", "CPI lookup"),),
    "Investigate": (("/investigation", "Scoped CPI"), ("/discovery", "Discovery")),
    "Knowledge": (("/semantic", "Semantic workspace"), ("/graph", "Economic graph"),
                  ("/discovery/graph", "Exploratory graph")),
    "Evidence": (("/knowledge-review", "Claim review"), ("/registry", "Rule registry"),
                 ("/impact", "Impact replay")),
}
PAGE_INTROS = {
    "/explore": "Retrieve an official CPI observation by geography, category, month and release edition.",
    "/investigation": "Review the exact scope, trace price movements and inspect the evidence behind each verified finding.",
    "/discovery": "Preview eligible native series and test retrospective associations within a bounded scope.",
    "/semantic": "Compare publisher concepts and exact series, then inspect the evidence for a proposed relationship.",
    "/graph": "Trace native terms, exact series and reviewed relationships in a pinned graph version.",
    "/discovery/graph": "Inspect the evidence paths created by exploratory discovery.",
    "/knowledge-review": "Inspect local review candidates and recorded decisions.",
    "/registry": "Inspect versioned rules and their review history.",
    "/impact": "Trace the claims affected by a rule change or publication revision.",
}


def text(value):
    return escape(str(value)) if value is not None else "—"


def friendly(value):
    return text(str(value).replace("_", " ")) if value is not None else "—"


def receipt(title, payload):
    body = escape(json.dumps(payload, ensure_ascii=False, indent=2, default=encode))
    return f"<details><summary>{escape(title)}</summary><pre>{body}</pre></details>"


def disclosure(title, body):
    return f"<details><summary>{escape(title)}</summary>{body}</details>"


def facts(items):
    return '<dl class="facts">' + "".join(
        f"<div><dt>{escape(label)}</dt><dd>{text(value)}</dd></div>"
        for label, value in items if value is not None and value != ""
    ) + "</dl>"


def table(headers, rows, numeric=()):
    head = "".join(f'<th scope="col">{escape(label)}</th>' for label in headers)
    body = "".join(
        "<tr>" + "".join(
            f'<td class="numeric">{cell}</td>' if index in numeric else f"<td>{cell}</td>"
            for index, cell in enumerate(row)
        ) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def shell(path, title, body, *, error=False, layout=None, primary_nav=None,
          kicker=None, lead=None, extra_styles=None):
    workspace = next((name for name, links in WORKSPACES.items()
                      if any(url == path for url, _ in links)), "Overview")
    primary = "".join(
        f'<a href="{links[0][0]}"' + (' aria-current="page"' if path == links[0][0] else
                                     ' aria-current="true"' if name == workspace else "")
        + f'>{name}</a>'
        for name, links in WORKSPACES.items()
    )
    if primary_nav:
        primary = "".join(
            f'<a href="{url}"' + (' aria-current="page"' if path == url else
                                  ' aria-current="true"' if url != "/" and path.startswith(url + "/") else "")
            + f'>{escape(label)}</a>' for url, label in primary_nav.items()
        )
    links = WORKSPACES[workspace]
    secondary = ""
    if len(links) > 1:
        secondary = '<nav class="workspace-nav wrap" aria-label="Workspace">' + "".join(
            f'<a href="{url}"' + (' aria-current="page"' if path == url else "") + f'>{label}</a>'
            for url, label in links
        ) + '</nav>'
    intro = PAGE_INTROS.get(path)
    heading = (
        '<header class="page-head">'
        f'<p class="kicker">{workspace} workspace</p><h1>{escape(title)}</h1>'
        + (f'<p class="lede">{intro}</p>' if intro and not error else "") + '</header>'
    )
    if kicker:
        heading = (
            '<header class="page-head">'
            f'<p class="kicker">{escape(kicker)}</p><h1>{escape(title)}</h1>'
            + (f'<p class="lede">{escape(lead)}</p>' if lead else "") + '</header>'
        )
    if path == "/" and not error and not kicker:
        heading = (
            '<header class="page-head overview-head"><p class="kicker">Indian official statistics</p>'
            '<h1>Economic research workstation</h1>'
            '<p class="lede">Look up official price data, investigate economic changes and trace each finding '
            'back to its source and release.</p></header>'
        )
    width = "wrap wb-layout" if layout == "workbench" else "wrap"
    extra_css = f'<link rel="stylesheet" href="{escape(extra_styles)}">' if extra_styles else ""
    body_class = ' class="evaluator"' if primary_nav else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<link rel="icon" href="data:,">'
        f'<title>{escape(title)} · Axiom</title><style>{STYLES}</style>{extra_css}</head><body{body_class}>'
        '<a class="skip-link" href="#content">Skip to content</a>'
        '<header class="masthead"><div class="wrap masthead-inner">'
        '<a class="identity" href="/" aria-label="Axiom overview"><span class="wordmark">Axiom</span>'
        '<span>Economic intelligence</span></a>'
        f'<nav class="nav" aria-label="Primary">{primary}</nav></div></header>{secondary}'
        f'<main class="{width}" id="content" tabindex="-1">{heading}{body}</main>'
        '<footer class="footer"><div class="wrap">Axiom · Official statistics research workspace</div></footer>'
        '</body></html>'
    )
