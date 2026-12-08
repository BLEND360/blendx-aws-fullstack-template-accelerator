"""The deploy workflow sends each step to the environment the run targets, never to a hard-coded one."""

from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "deploy.yml"


def test_every_step_targets_the_resolved_environment_and_none_is_hard_coded():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "'dev'" not in text and "'prod'" not in text
    assert "inputs.environment || " not in text
    assert "--env dev" not in text and "--env prod" not in text


def test_the_environment_scripts_all_receive_it():
    text = WORKFLOW.read_text(encoding="utf-8")
    for script in (
        "bootstrap.py --roles-only",
        "deploy_auth.py --stack-only",
        "deploy_data.py",
        "deploy_harness.py",
        "smoke_test.py",
    ):
        line = next(line for line in text.splitlines() if f"scripts/{script}" in line)
        assert '--env "${{ needs.target.outputs.env }}"' in line, script


def test_develop_deploys_to_staging_and_main_to_production():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "branches: [develop, main]" in text
    assert "env_name=production" in text and "env_name=staging" in text
    assert "options: [staging, production]" in text


def test_deploy_is_skipped_until_the_repository_variables_exist():
    text = WORKFLOW.read_text(encoding="utf-8")
    deploy_job = text.split("\n  deploy:\n", 1)[1]
    header = deploy_job.split("steps:", 1)[0]
    assert "if: vars.AWS_DIFF_ROLE_ARN != ''" in header
