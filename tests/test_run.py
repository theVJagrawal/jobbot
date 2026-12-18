"""End-to-end run with LinkedIn's HTTP replaced by the saved fixtures."""
import json
from pathlib import Path

from jobbot import main as runner

FIX = Path(__file__).parent / "fixtures"


class FakeResp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        if "seeMoreJobPostings" in url:
            # First page has cards, the next page is empty.
            return FakeResp((FIX / "linkedin_search.html").read_text() if params["start"] == 0 else "")
        return FakeResp((FIX / "linkedin_job.html").read_text())


def test_full_run(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        (Path(__file__).parent.parent / "config.yaml")
        .read_text()
        .replace("request_delay_seconds: 3", "request_delay_seconds: 0")
        .replace("rate_limit_wait_seconds: 45", "rate_limit_wait_seconds: 0")
    )
    state = tmp_path / "seen.json"
    fake = FakeSession()
    monkeypatch.setattr(runner, "make_session", lambda: fake)
    for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"):
        monkeypatch.delenv(k, raising=False)

    runner.run(cfg, state)
    out = capsys.readouterr().out
    # Lead title is dropped before its page is fetched; the other two match.
    assert "Lead Java Engineer" not in out
    assert "Java Backend Developer" in out and "Software Engineer II" in out
    assert "3-5 yrs" in out
    assert out.index("Software Engineer II") < out.index("Java Backend Developer")  # newest first
    detail_calls = [c for c in fake.calls if "jobPosting" in c]
    assert len(detail_calls) == 2

    saved = json.loads(state.read_text())
    assert len(saved["ids"]) == 3

    # Second run: everything is already seen, nothing printed, no detail fetches.
    fake.calls.clear()
    runner.run(cfg, state)
    assert capsys.readouterr().out.strip() == ""
    assert not [c for c in fake.calls if "jobPosting" in c]


class RateLimitedDetails(FakeSession):
    """Search works, but every job page answers 429."""

    def get(self, url, params=None, timeout=None):
        if "jobPosting" in url:
            self.calls.append(url)
            return FakeResp("", 429)
        return super().get(url, params, timeout)


def test_detail_429_is_retried_next_run(tmp_path, monkeypatch, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        (Path(__file__).parent.parent / "config.yaml").read_text()
        .replace("request_delay_seconds: 3", "request_delay_seconds: 0")
        .replace("rate_limit_wait_seconds: 45", "rate_limit_wait_seconds: 0")
    )
    state = tmp_path / "seen.json"
    monkeypatch.setattr(runner, "make_session", lambda: RateLimitedDetails())
    for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"):
        monkeypatch.delenv(k, raising=False)

    runner.run(cfg, state)
    assert capsys.readouterr().out.strip() == ""          # nothing sent blind
    saved = json.loads(state.read_text())
    assert list(saved["ids"]) == ["linkedin:4501419003"]  # only the Lead (title reject) is remembered
