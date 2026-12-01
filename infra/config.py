"""Reads project.toml and derives every resource name.

Stacks, scripts and CI take names from here; no resource name is written
literally anywhere else.
"""

import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

PROJECT_TOML = Path(__file__).resolve().parent.parent / "project.toml"

# Lowercase, hyphenated. The project name is at most 20 chars so that the longest derived name
# (the S3 bucket: name + "-production" + account + the longest region) stays under 63 chars,
# and the ALB name (name + "-production") stays under 32.
_NAME = re.compile(r"^[a-z](?!.*--)[a-z0-9-]{1,18}[a-z0-9]$")
_ACCOUNT = re.compile(r"^\d{12}$")
_VPC_ID = re.compile(r"^vpc-[0-9a-f]+$")
_SUBNET_ID = re.compile(r"^subnet-[0-9a-f]+$")
_REGION = re.compile(r"^[a-z]{2}(-[a-z]+)+-\d$")
# No wildcards: these go into the OIDC trust policy.
_GITHUB = re.compile(r"^[A-Za-z0-9._-]+$")

# Cognito accepts https, or http only for localhost; no wildcards, no fragments.
_CALLBACK_URL = re.compile(r"^(https://[^\s*#]+|http://localhost(:\d+)?(/[^\s*#]*)?)$")
# Cognito rejects these words in a hosted-UI domain prefix, and ours starts with the project name.
_COGNITO_RESERVED = ("aws", "amazon", "cognito")
# The two environments. Each has its own stacks and names, and deploys from one branch.
ENVIRONMENTS = {"staging": "develop", "production": "main"}  # environment -> branch that deploys to it
DEFAULT_ENVIRONMENT = "staging"  # used by local-only commands (scripts/setup.py) that do not pick one
# The SPA's dev server; always an allowed return address for sign-in and sign-out.
LOCAL_CALLBACK_URL = "http://localhost:5173/"

# The harness lives at harness/app/assistant/ and its CloudFormation outputs are Harness<Pascal>*.
HARNESS_NAME = "assistant"
AGENTCORE_TARGET = "default"


# Fargate's supported CPU/memory pairs (MiB). The network spans two zones, so at most two NAT gateways.
_FARGATE_MEMORY = {
    256: (512, 1024, 2048),
    512: tuple(range(1024, 4097, 1024)),
    1024: tuple(range(2048, 8193, 1024)),
    2048: tuple(range(4096, 16385, 1024)),
    4096: tuple(range(8192, 30721, 1024)),
}
MAX_NAT_GATEWAYS = 2


@dataclass(frozen=True)
class Sizing:
    desired_count: int
    cpu: int
    memory: int
    nat_gateways: int = 1  # cost lever: one NAT is a single point of failure for egress, two is one per zone


@dataclass(frozen=True)
class ExistingNetwork:
    """A VPC the template does not create: the app is deployed into these subnets, which stay untouched."""

    vpc_id: str
    private_subnets: dict[str, str]  # zone -> subnet id; the zones come from here, so synth needs no AWS lookup


@dataclass(frozen=True)
class Config:
    name: str
    env: str
    aws_account: str
    aws_region: str
    github_org: str
    github_repo: str
    harness_arn: str
    harness_endpoint: str
    harness_model_id: str
    model_ids: tuple[str, ...]
    auth_callback_urls: tuple[str, ...]
    environments: dict[str, Sizing]
    image_retention_count: int = 30
    existing_network: ExistingNetwork | None = None

    @property
    def prefix(self) -> str:
        """Every derived resource name starts with this: the project and the environment."""
        return f"{self.name}-{self.env}"

    @property
    def branch(self) -> str:
        """The branch that deploys to this environment, and the only one its deploy role trusts."""
        return ENVIRONMENTS[self.env]

    @property
    def uses_existing_network(self) -> bool:
        return self.existing_network is not None

    # Stacks
    @property
    def roles_stack(self) -> str:
        return f"{self.prefix}-roles"

    @property
    def auth_stack(self) -> str:
        return f"{self.prefix}-auth"

    @property
    def data_stack(self) -> str:
        return f"{self.prefix}-data"

    @property
    def app_stack(self) -> str:
        return f"{self.prefix}-app"

    @property
    def network_stack(self) -> str:
        return f"{self.prefix}-network"

    def sizing(self, env: str) -> Sizing:
        if env not in self.environments:
            raise ValueError(
                f"environment {env!r} is not defined in project.toml; valid: {', '.join(self.environments)}"
            )
        return self.environments[env]

    def role_arn(self, role_name: str) -> str:
        return f"arn:aws:iam::{self.aws_account}:role/{role_name}"

    @property
    def diff_role(self) -> str:
        return f"{self.prefix}-github-diff"

    # Sign-in (Cognito)
    @property
    def user_pool(self) -> str:
        return f"{self.prefix}-users"

    @property
    def app_client(self) -> str:
        return f"{self.prefix}-web"

    @property
    def cognito_domain_prefix(self) -> str:
        """Unique per region, so the account disambiguates, like the web bucket."""
        return f"{self.prefix}-{self.aws_account}"

    # Compute
    @property
    def ecr_repository(self) -> str:
        return self.prefix

    @property
    def cluster(self) -> str:
        return f"{self.prefix}-cluster"

    @property
    def service(self) -> str:
        return f"{self.prefix}-api"

    @property
    def load_balancer(self) -> str:
        return self.prefix

    @property
    def log_group(self) -> str:
        return f"/{self.prefix}/api"

    @property
    def auth_jwt_secret_name(self) -> str:
        return f"{self.prefix}/auth-jwt-secret"

    # Data
    @property
    def sessions_table(self) -> str:
        return f"{self.prefix}-sessions"

    @property
    def items_table(self) -> str:
        return f"{self.prefix}-items"

    # IAM
    @property
    def deploy_role(self) -> str:
        return f"{self.prefix}-github-deploy"

    @property
    def task_role(self) -> str:
        return f"{self.prefix}-task"

    @property
    def execution_role(self) -> str:
        return f"{self.prefix}-execution"

    @property
    def harness_execution_role(self) -> str:
        return f"{self.prefix}-harness-execution"

    # Frontend. Bucket names are global, so account and region disambiguate.
    @property
    def web_bucket(self) -> str:
        return f"{self.prefix}-web-{self.aws_account}-{self.aws_region}"

    # Starter harness, named per the platform convention
    @property
    def agentcore_project(self) -> str:
        return self.prefix.replace("-", "")  # agentcore.json names are alphanumeric

    @property
    def harness_stack(self) -> str:
        return f"AgentCore-{self.agentcore_project}-{AGENTCORE_TARGET}"

    @property
    def harness_logical_name(self) -> str:
        """toPascalId(name): outputs are Harness<this>{Id,Arn,Status,Version,AgentRuntimeArn}."""
        return HARNESS_NAME.title().replace("_", "")

    @property
    def deploys_starter_harness(self) -> bool:
        return not self.harness_arn


def _network_errors(network: ExistingNetwork, region: str) -> list[str]:
    errors = []
    if not _VPC_ID.match(network.vpc_id):
        errors.append(f"network.vpc_id {network.vpc_id!r}: expected vpc-<hex id>")
    zones = network.private_subnets
    if len(zones) < 2:
        errors.append("network.private_subnets: list a private subnet in at least two zones")
    for zone, subnet in zones.items():
        if not re.fullmatch(rf"{re.escape(region)}[a-z]", zone):
            errors.append(f"network.private_subnets {zone!r}: not a zone of {region}")
        if not _SUBNET_ID.match(str(subnet)):
            errors.append(f"network.private_subnets {zone!r}: {subnet!r} is not a subnet id (subnet-<hex id>)")
    return errors


def load(path: Path = PROJECT_TOML, env: str = DEFAULT_ENVIRONMENT) -> Config:
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    project, harness = raw["project"], raw["harness"]
    if env not in ENVIRONMENTS:
        raise ValueError(f"environment {env!r} is not one of {', '.join(ENVIRONMENTS)}")
    network = raw.get("network")
    ecr = raw.get("ecr", {})
    errors = []

    if not isinstance(ecr, dict):
        errors.append("ecr: must be a table")
        ecr = {}
    image_retention_count = ecr.get("image_retention_count", 30)
    if type(image_retention_count) is not int or image_retention_count < 1:
        errors.append(f"ecr.image_retention_count {image_retention_count!r}: must be a positive integer")
        image_retention_count = 30

    model_ids = harness["model_ids"]
    if not isinstance(model_ids, list):
        errors.append("harness.model_ids: must be a list of model ids")
        model_ids = []

    sizing_keys = {f.name for f in fields(Sizing)}
    environments = {}
    for section_name, section in raw["environments"].items():
        if unknown := sorted(set(section) - sizing_keys):
            errors.append(f"environments.{section_name}: unknown keys {unknown}; valid: {sorted(sizing_keys)}")
            continue
        try:
            environments[section_name] = Sizing(**section)
        except TypeError as e:
            errors.append(f"environments.{section_name}: {e}")

    config = Config(
        name=project["name"],
        env=env,
        aws_account=str(project["aws_account"]),
        aws_region=project["aws_region"],
        github_org=project["github_org"],
        github_repo=project["github_repo"],
        harness_arn=harness.get("arn", ""),
        harness_endpoint=harness["endpoint"],
        harness_model_id=harness["model_id"],
        model_ids=tuple(model_ids),
        auth_callback_urls=tuple(raw.get("auth", {}).get("callback_urls", [])),
        environments=environments,
        image_retention_count=image_retention_count,
        existing_network=(
            ExistingNetwork(network.get("vpc_id", ""), dict(network.get("private_subnets", {})))
            if network is not None
            else None
        ),
    )

    if not _NAME.match(config.name):
        errors.append(f"project.name {config.name!r}: 3-24 chars, lowercase letters, digits, single hyphens")
    if not _ACCOUNT.match(config.aws_account):
        errors.append(f"project.aws_account {config.aws_account!r}: must be 12 digits")
    if not _REGION.match(config.aws_region):
        errors.append(f"project.aws_region {config.aws_region!r}: not an AWS region")
    if not _GITHUB.match(config.github_org) or not _GITHUB.match(config.github_repo):
        errors.append("project.github_org / github_repo: letters, digits, '.', '_', '-' only")
    if any(word in config.name for word in _COGNITO_RESERVED):
        errors.append(
            f"project.name {config.name!r}: must not contain 'aws', 'amazon' or 'cognito' (Cognito domain rule)"
        )
    for url in config.auth_callback_urls:
        if not _CALLBACK_URL.match(url):
            errors.append(f"auth.callback_urls {url!r}: use https://..., or http://localhost, with no '*' or '#'")
    if not config.model_ids:
        errors.append("harness.model_ids: must list at least one model")
    if config.deploys_starter_harness and config.harness_model_id not in config.model_ids:
        errors.append("harness.model_id: must be one of harness.model_ids")
    # The starter harness's endpoints are managed by the platform's
    # point-harness-alias.sh, which only knows these two.
    if config.deploys_starter_harness and config.harness_endpoint not in ("STAGING", "PROD"):
        errors.append("harness.endpoint: must be STAGING or PROD for the starter harness")
    if not config.harness_endpoint:
        errors.append("harness.endpoint: required")
    if unknown_envs := sorted(set(config.environments) - set(ENVIRONMENTS)):
        errors.append(f"environments: {unknown_envs} not allowed; the environments are {', '.join(ENVIRONMENTS)}")
    if env not in config.environments:
        errors.append(f"environments.{env}: missing from project.toml")
    for env, size in config.environments.items():
        if size.memory not in _FARGATE_MEMORY.get(size.cpu, ()):
            errors.append(f"environments.{env}: cpu={size.cpu}, memory={size.memory} is not a Fargate combination")
        if not 1 <= size.nat_gateways <= MAX_NAT_GATEWAYS:
            errors.append(f"environments.{env}.nat_gateways {size.nat_gateways}: must be 1 to {MAX_NAT_GATEWAYS}")
    if config.existing_network:
        errors += _network_errors(config.existing_network, config.aws_region)
    if errors:
        raise ValueError(f"{path}:\n  " + "\n  ".join(errors))
    return config
