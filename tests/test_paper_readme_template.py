"""The agent gets the README template from the paper's experiments only when the config asks
for it."""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    RESTBenchmarkConfig, RESTPromptRenderer,
)

TEMPLATES = (Path(__file__).resolve().parent.parent / "src" / "staminabench" / "benchmarks"
             / "restful_server_generation" / "templates")
# This md5 pins the template used in the paper's experiments.
PAPER_TEMPLATE_MD5 = "9fc2368381821b2a914e65e65ce85198"
RANGE_RULE = "outside its declared min/max range"


def _agent_readme(tmp_path, **overrides):
    config = RESTBenchmarkConfig(**overrides)
    RESTPromptRenderer().setup_agent_working_dir("spec", tmp_path, config)
    return (tmp_path / "README.md").read_text()


def test_the_paper_template_is_unchanged():
    content = (TEMPLATES / "README_template_paper.md").read_bytes()
    assert hashlib.md5(content).hexdigest() == PAPER_TEMPLATE_MD5


def test_the_default_readme_describes_the_range_rule(tmp_path):
    assert RANGE_RULE in _agent_readme(tmp_path)


def test_the_flag_gives_the_paper_readme(tmp_path):
    readme = _agent_readme(tmp_path, paper_readme_template=True)
    assert RANGE_RULE not in readme
    assert "${LANG}" not in readme and "${DB}" not in readme
    assert "python" in readme
