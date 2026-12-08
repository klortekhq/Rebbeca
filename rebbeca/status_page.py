"""Self-contained read-only view of the local objective queue."""
from html import escape

from .objectives import list_recent


def render(core, language="es"):
    if language == "es":
        heading, project, status, empty = "Objetivos de Rebbeca", "Proyecto", "Estado", "Aún no hay objetivos."
        states = {"pending": "Pendiente", "verified": "Verificado", "failed": "Fallido"}
    else:
        heading, project, status, empty = "Rebbeca objectives", "Project", "Status", "No objectives yet."
        states = {"pending": "Pending", "verified": "Verified", "failed": "Failed"}
    rows = "".join(
        f'<tr><td><code>{escape(row["id"])}</code></td><td>{escape(row["project"])}</td>'
        f'<td>{states[row["state"]]}</td></tr>' for row in list_recent(core)
    )
    content = (f'<div class="table" tabindex="0" role="region" aria-label="{heading}"><table>'
               f'<thead><tr><th scope="col">ID</th><th scope="col">{project}</th>'
               f'<th scope="col">{status}</th></tr></thead><tbody>{rows}</tbody></table></div>'
               if rows else f"<p>{empty}</p>")
    return f"""<!doctype html>
<html lang="{language}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{heading}</title>
<style>
:root {{ color-scheme: light dark; font-family: system-ui, sans-serif }}
body {{ max-width: 62rem; margin: auto; padding: 1.5rem; line-height: 1.5 }}
.table {{ overflow: auto }} table {{ border-collapse: collapse; width: 100% }}
th, td {{ text-align: left; padding: .65rem; border-bottom: 1px solid GrayText }}
code {{ word-break: break-all }}
</style>
<main><h1>{heading}</h1>{content}</main>
</html>
"""
