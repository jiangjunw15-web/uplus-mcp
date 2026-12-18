"""Regression tests for v0.8.22 optimizations and experiment submission tools."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import docx
import pytest

from uplus_mcp import __version__
from uplus_mcp.browser import BrowserSession, UplusError
from uplus_mcp.config import Config
from uplus_mcp.engine import PatrolEngine
from uplus_mcp.experiment import Attachment, ExperimentDetail, ExperimentOperator


def _make_config(tmp_path: Path) -> Config:
    return Config(
        base_url="https://www.eduplus.net",
        report_dir=str(tmp_path / "reports"),
        allowed_io_paths=[str(tmp_path)],
    )


# --------------------------------------------------------------------------- #
# 1. BrowserSession.open() navigation-interruption retry
# --------------------------------------------------------------------------- #
class _FakeNavPage:
    def __init__(self, fail_once: bool = True, land_url: str = "https://www.eduplus.net/"):
        self.url = "about:blank"
        self.goto_calls: list[str] = []
        self._fail_once = fail_once
        self._land_url = land_url
        self.wait_calls = 0

    def goto(self, target: str, wait_until: str = "domcontentloaded", timeout: int = 30000):
        self.goto_calls.append(target)
        if self._fail_once and len(self.goto_calls) == 1:
            self.url = self._land_url
            raise RuntimeError(
                f'Page.goto: Navigation to "{target}" is interrupted by another navigation to "{self._land_url}"'
            )
        self.url = target

    def wait_for_load_state(self, state: str, timeout: int = 8000):
        self.wait_calls += 1

    def is_closed(self) -> bool:
        return False


def test_open_retries_on_interrupted_navigation(tmp_path: Path):
    cfg = _make_config(tmp_path)
    session = object.__new__(BrowserSession)
    session.config = cfg
    session.base_url = cfg.base_url.rstrip("/")
    session._started = True
    session._token_probed = True
    fake_page = _FakeNavPage(fail_once=True, land_url="https://www.eduplus.net/")
    session._page = fake_page

    page = session.open("/home/index", settle=False)
    assert page is fake_page
    assert len(fake_page.goto_calls) == 2
    assert fake_page.url == "https://www.eduplus.net/home/index"
    assert fake_page.wait_calls == 1


def test_open_skips_retry_when_redirected_to_login(tmp_path: Path):
    cfg = _make_config(tmp_path)
    session = object.__new__(BrowserSession)
    session.config = cfg
    session.base_url = cfg.base_url.rstrip("/")
    session._started = True
    session._token_probed = True
    fake_page = _FakeNavPage(fail_once=True, land_url="https://uc.eduplus.net/login")
    session._page = fake_page

    page = session.open("/home/index", settle=False)
    assert page is fake_page
    assert len(fake_page.goto_calls) == 1
    assert "login" in fake_page.url


def test_open_reraises_unrelated_navigation_error(tmp_path: Path):
    cfg = _make_config(tmp_path)
    session = object.__new__(BrowserSession)
    session.config = cfg
    session.base_url = cfg.base_url.rstrip("/")
    session._started = True
    session._token_probed = True

    bad_page = MagicMock()
    bad_page.url = "about:blank"
    bad_page.is_closed.return_value = False
    bad_page.goto.side_effect = RuntimeError("net::ERR_NAME_NOT_RESOLVED")
    session._page = bad_page

    with pytest.raises(RuntimeError, match="ERR_NAME_NOT_RESOLVED"):
        session.open("/home/index", settle=False)


# --------------------------------------------------------------------------- #
# 2. ExperimentOperator.read_detail(): 成果物 parsing & ONLYOFFICE discovery
# --------------------------------------------------------------------------- #
class _FakeDetailPage:
    def __init__(self, body_text: str, onlyoffice_items=None):
        self.url = "https://www.eduplus.net/course/course/c1/ExperimentPage/expInfo/e1/stu_experiments/s1/labsubmit"
        self._body = body_text
        self._onlyoffice = onlyoffice_items or []

    def wait_for_load_state(self, state: str, timeout: int = 8000):
        pass

    def inner_text(self, selector: str) -> str:
        return self._body

    def evaluate(self, script: str, arg=None):
        if "exp-info-tab-btn" in script:
            return True
        if "performance.getEntriesByType" in script:
            return self._onlyoffice
        return []


def test_read_detail_extracts_artifact_filename_and_onlyoffice_manual(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("uplus_mcp.experiment.time.sleep", lambda _: None)
    body = (
        "实验一\n已提交\n环境：无\n提交物：实验报告、成果物\n"
        "实验起止时间：-- 至 2026-12-20 23:59\n"
        "成果物：2413041240_胡奕波_实验一.zip删除重新上传\n下载\n"
        "实验报告：实验一_胡奕波.docx下载\n"
    )
    fake_page = _FakeDetailPage(
        body,
        onlyoffice_items=[
            {"name": "实验一.docx", "href": "https://privatefile.eduplus.net/doc/exp1.docx?Signature=abc"},
            {"name": "evil.docx", "href": "file:///etc/passwd"},
        ],
    )
    session = MagicMock()
    session.open.return_value = fake_page

    op = ExperimentOperator(_make_config(tmp_path), session)
    detail = op.read_detail("c1", "e1", "s1")

    assert detail.submitted_files == ["2413041240_胡奕波_实验一.zip", "实验一_胡奕波.docx"]
    assert len(detail.manual_links) == 1
    assert detail.manual_links[0].name == "实验一.docx"
    assert detail.manual_links[0].href.startswith("https://privatefile.eduplus.net/")


def test_download_experiment_materials_extracts_docx_manual_text(tmp_path: Path, monkeypatch):
    cfg = _make_config(tmp_path)
    sample_docx = tmp_path / "manual_src.docx"
    d = docx.Document()
    d.add_paragraph("实验一 算法基础实验")
    d.add_paragraph("实验目的：掌握 BF 串匹配算法。")
    d.add_paragraph("实验内容：实现串匹配并分析复杂度。")
    d.save(str(sample_docx))

    session = MagicMock()
    session.download_to.side_effect = lambda url, dest: _copy_to(sample_docx, dest)
    client = MagicMock()
    operator = MagicMock()
    engine = PatrolEngine(cfg, session, client, operator)
    monkeypatch.setattr(engine, "_guard_account", lambda: None)

    detail = ExperimentDetail(
        course_id="c1", exp_id="e1", stu_exp_id="s1",
        name="实验一", material="实验报告、成果物",
        manual_text="侧边栏导航外壳",
        manual_links=[Attachment(name="实验一.docx", href="https://privatefile.eduplus.net/exp1.docx")],
    )
    fake_op = MagicMock()
    fake_op.read_detail.return_value = detail
    fake_op.collect_requirements.return_value = "提交物：实验报告、成果物\n\n侧边栏导航外壳"
    fake_op.find_report_template.return_value = None
    fake_op._experiment_label.return_value = "实验一"
    monkeypatch.setattr(engine, "_experiment_operator", lambda: fake_op)
    monkeypatch.setattr("uplus_mcp.materials.walk", lambda *a, **kw: [])

    res = engine.download_experiment_materials("c1", "e1", "s1")
    assert "manual_extracted_text" in res
    assert "实验目的：掌握 BF 串匹配算法" in res["manual_extracted_text"]
    assert "实验目的：掌握 BF 串匹配算法" in res["requirements"]


def _copy_to(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src.read_bytes())
    return dest


# --------------------------------------------------------------------------- #
# 3. ExperimentOperator.withdraw_experiment() & submit_experiment()
# --------------------------------------------------------------------------- #
class _FakeSubmitPage:
    def __init__(self, initial_submitted: bool = False):
        self.url = "https://www.eduplus.net/course/course/c1/ExperimentPage/expInfo/e1/stu_experiments/s1/labsubmit"
        self.submitted = initial_submitted
        self.uploaded_files: list[str] = []
        self.editor_open = False
        self.editor_html = ""

    def wait_for_load_state(self, state: str, timeout: int = 8000):
        pass

    def inner_text(self, selector: str) -> str:
        status = "已提交\n撤回" if self.submitted else "未提交\n编辑\n提交"
        fname = Path(self.uploaded_files[-1]).name if self.uploaded_files else ""
        return f"实验一\n{status}\n成果物：{fname}"

    def locator(self, selector: str):
        page = self

        class _Loc:
            def count(self):
                return 1

            @property
            def first(self):
                return self

            def set_input_files(self, path: str):
                page.uploaded_files.append(path)

        return _Loc()

    def evaluate(self, script: str, arg=None):
        if "=== '撤回'" in script:
            if not self.submitted:
                return False
            self.submitted = False
            return True
        if "=== '确定'" in script:
            return True
        if "hasUpload" in script:
            return not self.submitted
        if "=== '编辑'" in script:
            self.editor_open = True
            return True
        if "ckeditorInstance.setData" in script and arg is not None:
            self.editor_html = str(arg)
            return len(self.editor_html)
        if "typeof ed.ckeditorInstance.setData" in script:
            return self.editor_open
        if "=== '退出编辑'" in script:
            self.editor_open = False
            return True
        if "=== '提交'" in script:
            self.submitted = True
            return True
        return None


def test_withdraw_already_unsubmitted(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("uplus_mcp.experiment.time.sleep", lambda _: None)
    fake_page = _FakeSubmitPage(initial_submitted=False)
    session = MagicMock()
    session.open.return_value = fake_page
    op = ExperimentOperator(_make_config(tmp_path), session)

    res = op.withdraw_experiment("c1", "e1", "s1")
    assert res["withdrawn"] is False
    assert res["already_unsubmitted"] is True


def test_submit_refuses_overwrite_without_flag(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("uplus_mcp.experiment.time.sleep", lambda _: None)
    fake_page = _FakeSubmitPage(initial_submitted=True)
    session = MagicMock()
    session.open.return_value = fake_page
    op = ExperimentOperator(_make_config(tmp_path), session)

    res = op.submit_experiment("c1", "e1", "s1", report_html="<p>new</p>")
    assert res["submitted"] is False
    assert res["status"] == "已提交"
    assert "withdraw_if_submitted" in res["message"]


def test_submit_rejects_path_outside_allowed_roots(tmp_path: Path):
    session = MagicMock()
    op = ExperimentOperator(_make_config(tmp_path), session)
    outside = tmp_path.parent / "outside_secret.zip"
    with pytest.raises(PermissionError, match="allowed_io_paths"):
        op.submit_experiment("c1", "e1", "s1", result_file=str(outside))


def test_submit_full_flow_with_withdraw_upload_and_report(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("uplus_mcp.experiment.time.sleep", lambda _: None)
    artifact = tmp_path / "exp1.zip"
    artifact.write_bytes(b"PK\x03\x04demo")

    fake_page = _FakeSubmitPage(initial_submitted=True)
    session = MagicMock()
    session.open.return_value = fake_page
    op = ExperimentOperator(_make_config(tmp_path), session)

    res = op.submit_experiment(
        "c1", "e1", "s1",
        result_file=str(artifact),
        report_html="<h2>实验一</h2><p>正文</p>",
        withdraw_if_submitted=True,
        submit=True,
    )
    assert res["submitted"] is True
    assert res["withdrew_first"] is True
    assert res["uploaded_file"] == "exp1.zip"
    assert res["report_html_length"] == len("<h2>实验一</h2><p>正文</p>")
    assert fake_page.editor_html == "<h2>实验一</h2><p>正文</p>"


def test_version_and_mcp_tools_registered():
    import uplus_mcp.server as srv

    assert __version__ == "0.8.22"
    assert hasattr(srv, "uplus_withdraw_experiment")
    assert hasattr(srv, "uplus_submit_experiment")
