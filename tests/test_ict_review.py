from quantscreen.journal import ict_review as IR


def _p(r, conf, setup="ict", source="manual", status="settled"):
    return {"setup_id": setup, "source": source, "status": status, "realised_r": r, "confluences": conf}


def test_groups_only_your_settled_ict_trades():
    core = ",".join(IR.PREFIX + k for k in IR.CORE)
    plans = [_p(2.0, core + ",ICT entry: market on break"), _p(-1.0, "ICT sweep,ICT entry: limit FVG edge"),
             _p(5.0, core, setup="engine.x"), _p(1.0, core, source="paper"), _p(1.0, core, status="open")]
    d = IR.review(plans)
    assert d["all"]["trades"] == 2 and d["all"]["total_r"] == 1.0
    assert d["rules_as_written"]["all_core_steps"]["trades"] == 1 and d["rules_as_written"]["all_core_steps"]["avg_r"] == 2.0
    assert d["rules_as_written"]["a_core_step_skipped"]["avg_r"] == -1.0
    sweep = next(s for s in d["by_step"] if s["step"] == IR.CORE["sweep"])
    assert sweep["ticked"]["trades"] == 2 and sweep["not_ticked"]["trades"] == 0
    ent = {c["choice"]: c for c in d["by_choice"]["entry"]}
    assert ent["market on break"]["trades"] == 1 and ent["limit FVG edge"]["avg_r"] == -1.0
    assert d["all"]["label"] == "far too few to judge"


def test_stored_values_fit_the_journal_limits():
    vals = [IR.PREFIX + k for k in {**IR.CORE, **IR.EXTRA}] + [f"{IR.PREFIX}{k}: {o}" for k, os in IR.CHOICES.items() for o in os]
    assert all(len(v) <= 40 and "," not in v for v in vals)
    assert len(IR.CORE) + len(IR.EXTRA) + len(IR.CHOICES) <= 20


def test_journal_form_matches_the_checklist():
    from pathlib import Path
    html = Path(__file__).resolve().parents[1].joinpath("app", "static", "index.html").read_text()
    for k in {**IR.CORE, **IR.EXTRA}:
        assert f'value="{IR.PREFIX}{k}"' in html.replace("&#x27;", "'")
    for k, opts in IR.CHOICES.items():
        for o in opts:
            assert f'value="{IR.PREFIX}{k}: {o}"' in html
