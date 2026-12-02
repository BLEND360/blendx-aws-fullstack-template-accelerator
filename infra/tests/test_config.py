import pytest

import config

VALID = """
[project]
name = "acme-portal"
aws_account = "111122223333"
aws_region = "eu-west-1"
github_org = "ACME"
github_repo = "portal"

[harness]
arn = ""
endpoint = "PROD"
model_id = "model-a"
model_ids = ["model-a", "model-b"]

[environments.staging]
desired_count = 1
cpu = 256
memory = 512
"""


def write(tmp_path, text):
    path = tmp_path / "project.toml"
    path.write_text(text)
    return path


def test_repo_project_toml_is_valid():
    config.load()


def test_every_name_derives_from_project_name(tmp_path):
    c = config.load(write(tmp_path, VALID))
    names = {
        p: getattr(c, p)
        for p, v in vars(config.Config).items()
        if isinstance(v, property) and isinstance(getattr(c, p), str)
    }
    assert names["sessions_table"] == "acme-portal-staging-sessions"
    assert names["web_bucket"] == "acme-portal-staging-web-111122223333-eu-west-1"
    assert names["harness_stack"] == "AgentCore-acmeportalstaging-default"
    assert names["harness_logical_name"] == "Assistant"
    for prop, value in names.items():
        if prop not in ("harness_logical_name", "branch"):
            assert "acme-portal-staging" in value or "acmeportalstaging" in value, prop


def test_starter_harness_skipped_when_arn_set(tmp_path):
    c = config.load(write(tmp_path, VALID.replace('arn = ""', 'arn = "arn:aws:x"')))
    assert not c.deploys_starter_harness
    assert config.load(write(tmp_path, VALID)).deploys_starter_harness


def test_environments_parsed(tmp_path):
    c = config.load(write(tmp_path, VALID))
    assert c.environments == {"staging": config.Sizing(1, 256, 512)}


def test_ecr_image_retention_defaults_to_thirty(tmp_path):
    assert config.load(write(tmp_path, VALID)).image_retention_count == 30


def test_ecr_image_retention_can_be_configured(tmp_path):
    c = config.load(write(tmp_path, VALID + "\n[ecr]\nimage_retention_count = 12\n"))
    assert c.image_retention_count == 12


@pytest.mark.parametrize("value", ["0", "-1", "true", '"30"'])
def test_ecr_image_retention_must_be_a_positive_integer(tmp_path, value):
    with pytest.raises(ValueError, match=r"ecr\.image_retention_count"):
        config.load(write(tmp_path, VALID + f"\n[ecr]\nimage_retention_count = {value}\n"))


@pytest.mark.parametrize(
    "old,new",
    [
        ('name = "acme-portal"', 'name = "Acme_Portal"'),
        ('name = "acme-portal"', 'name = "a--b"'),
        ('name = "acme-portal"', 'name = "' + "a" * 25 + '"'),
        ('aws_account = "111122223333"', 'aws_account = "123"'),
        ('aws_region = "eu-west-1"', 'aws_region = "europe"'),
        ('github_repo = "portal"', 'github_repo = "*"'),
        ('model_ids = ["model-a", "model-b"]', "model_ids = []"),
        ('model_id = "model-a"', 'model_id = "model-z"'),
        ('endpoint = "PROD"', 'endpoint = "LIVE"'),
    ],
)
def test_invalid_values_rejected(tmp_path, old, new):
    with pytest.raises(ValueError):
        config.load(write(tmp_path, VALID.replace(old, new)))


def test_unknown_sizing_key_is_a_validation_error(tmp_path):
    with pytest.raises(ValueError, match=r"environments.staging: unknown keys \['nat_gateway'\]"):
        config.load(write(tmp_path, VALID + "nat_gateway = 2\n"))


def test_missing_sizing_key_is_a_validation_error(tmp_path):
    with pytest.raises(ValueError, match=r"environments.staging"):
        config.load(write(tmp_path, VALID.replace("cpu = 256\n", "")))


def test_scalar_model_ids_is_rejected_not_split_into_characters(tmp_path):
    with pytest.raises(ValueError, match="model_ids: must be a list"):
        config.load(write(tmp_path, VALID.replace('model_ids = ["model-a", "model-b"]', 'model_ids = "model-a"')))


def test_auth_names_and_default_callbacks(tmp_path):
    c = config.load(write(tmp_path, VALID))
    assert (c.user_pool, c.app_client) == ("acme-portal-staging-users", "acme-portal-staging-web")
    assert c.cognito_domain_prefix == "acme-portal-staging-111122223333"
    assert c.auth_callback_urls == ()


def test_extra_callback_urls_are_read(tmp_path):
    text = VALID + '\n[auth]\ncallback_urls = ["https://app.acme.test/", "http://localhost:3000/"]\n'
    assert config.load(write(tmp_path, text)).auth_callback_urls == ("https://app.acme.test/", "http://localhost:3000/")


@pytest.mark.parametrize(
    "url", ["http://app.acme.test/", "https://*.acme.test/", "https://app.acme.test/#x", "ftp://x"]
)
def test_invalid_callback_url_is_rejected_naming_it(tmp_path, url):
    with pytest.raises(ValueError, match="callback_urls"):
        config.load(write(tmp_path, VALID + f'\n[auth]\ncallback_urls = ["{url}"]\n'))


@pytest.mark.parametrize("name", ["my-aws-app", "cognito-demo", "amazon-shop"])
def test_name_cognito_cannot_put_in_a_domain_is_rejected(tmp_path, name):
    with pytest.raises(ValueError, match="Cognito"):
        config.load(write(tmp_path, VALID.replace("acme-portal", name)))


# ----------------------------------------- environments -----------------------------------------
@pytest.mark.parametrize("env", ["dev", "prod", "qa", "Staging", ""])
def test_only_staging_and_production_are_environments(tmp_path, env):
    with pytest.raises(ValueError, match="not one of staging, production"):
        config.load(write(tmp_path, VALID), env)


def test_each_environment_has_its_own_prefix_and_branch(tmp_path):
    path = write(tmp_path, VALID + "\n[environments.production]\ndesired_count = 2\ncpu = 512\nmemory = 1024\n")
    staging, production = config.load(path, "staging"), config.load(path, "production")
    assert (staging.prefix, staging.branch) == ("acme-portal-staging", "develop")
    assert (production.prefix, production.branch) == ("acme-portal-production", "main")
    assert production.sessions_table == "acme-portal-production-sessions"
    assert production.roles_stack == "acme-portal-production-roles"


def test_an_environment_missing_from_project_toml_is_named(tmp_path):
    with pytest.raises(ValueError, match=r"environments\.production: missing from project.toml"):
        config.load(write(tmp_path, VALID), "production")


def test_the_default_environment_is_staging(tmp_path):
    assert config.load(write(tmp_path, VALID)).env == config.DEFAULT_ENVIRONMENT == "staging"


# The longest project name and region the template accepts, in both environments. Every derived name
# must fit its AWS limit. The bucket limit (63) and the ALB limit (32) are the tight ones.
@pytest.mark.parametrize("env", ["staging", "production"])
def test_the_longest_names_fit_their_aws_limits(tmp_path, env):
    long_name = "x" + "y-" * 9 + "z"  # 20 chars: the longest name the template accepts
    text = VALID.replace('name = "acme-portal"', f'name = "{long_name}"').replace(
        'aws_region = "eu-west-1"', 'aws_region = "ap-southeast-2"'
    )
    text += "\n[environments.production]\ndesired_count = 2\ncpu = 512\nmemory = 1024\n"
    c = config.load(write(tmp_path, text), env)
    assert len(c.web_bucket) <= 63
    assert len(c.load_balancer) <= 32
    assert len(c.cognito_domain_prefix) <= 63
    assert len(c.deploy_role) <= 64 and len(c.harness_execution_role) <= 64
    assert len(c.agentcore_project) <= 48


def test_a_project_name_over_20_chars_is_refused(tmp_path):
    too_long = "x" + "y-" * 10 + "z"  # 21 chars
    with pytest.raises(ValueError, match="project.name"):
        config.load(write(tmp_path, VALID.replace('name = "acme-portal"', f'name = "{too_long}"')))
