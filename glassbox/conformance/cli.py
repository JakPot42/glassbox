"""cli.py — `glassbox check <manifest.yaml>`. Click + Rich, same CLI stack
as every other CLI tool in the portfolio."""
from __future__ import annotations

import json as json_module
from pathlib import Path

import click
from rich import box
from rich.console import Console
from rich.table import Table

from .manifest import load_manifest
from .models import Score
from .runner import load_spec, report_to_dict, run_conformance_check

console = Console()

_SCORE_STYLE = {
    Score.PASS: "green",
    Score.WARN: "yellow",
    Score.FAIL: "red",
    Score.ERROR: "bold red",
}


@click.group()
def main():
    """Glassbox conformance checker."""


@main.command()
@click.argument("manifest_path", type=click.Path(exists=True))
@click.option("--json", "as_json", is_flag=True, help="Print the full JSON report instead of a table.")
@click.option("--spec", "spec_path", type=click.Path(exists=True), default=None, help="Path to glassbox-spec.json (defaults to the bundled spec).")
def check(manifest_path: str, as_json: bool, spec_path: str | None):
    """Run the conformance checker against MANIFEST_PATH and print the result."""
    manifest = load_manifest(manifest_path)
    spec = load_spec(spec_path) if spec_path else load_spec()
    report = run_conformance_check(manifest, spec)
    result = report_to_dict(report, spec)

    if as_json:
        click.echo(json_module.dumps(result, indent=2))
        return

    console.print(f"\n[bold]Glassbox Conformance Report -- {manifest.target_project}[/bold]")
    console.print(f"Target: {manifest.target_path}")
    console.print(f"Tier: [bold]{result['tier']}[/bold]  Overall: {result['overall_score']}/100\n")

    table = Table(box=box.ASCII2)
    table.add_column("Criterion")
    table.add_column("Score")
    table.add_column("Reason")
    for cr in result["criteria_results"]:
        style = _SCORE_STYLE.get(Score(cr["score"]), "")
        table.add_row(cr["criterion_id"], f"[{style}]{cr['score']}[/{style}]", cr["reason"])
    console.print(table)

    console.print("\n[bold]Category scores:[/bold]")
    for cat_id, score in result["category_scores"].items():
        console.print(f"  {cat_id}: {score}/100")


if __name__ == "__main__":
    main()
