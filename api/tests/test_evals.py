from pathlib import Path

from readquest.evals.__main__ import main


def test_golden_set_gate_passes(tmp_path: Path) -> None:
    assert main(["--out", str(tmp_path / "evals.md")]) == 0
    report = (tmp_path / "evals.md").read_text()
    assert "8/8 ok" in report


def test_generation_mode_with_fake_llm(tmp_path: Path) -> None:
    # The fake LLM ignores targets, so most cases fall back; the harness
    # still has to run end to end and write a report.
    main(["--provider", "fake", "--out", str(tmp_path / "gen.md"), "--min-pass-rate", "0"])
    assert "generate" in (tmp_path / "gen.md").read_text()
