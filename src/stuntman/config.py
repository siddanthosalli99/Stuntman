"""stuntman.yaml: how to rehearse this repo. Every setting has a default."""

from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import CouldNotRehearse

FILE = "stuntman.yaml"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # A typing mistake must not silently switch a check off.


class Traffic(Strict):
    url: str = Field(description="Terraform attribute with the app's URL", pattern=r"^.+\..+\..+$")
    path: str = "/"
    method: str = "GET"
    headers: dict[str, str] = {}
    body: str = Field("", description="{id} is replaced by a new ID for each request")
    expect: int = 200
    saved_in: list[str] = Field([], description="Resources where each request's ID must turn up")


class Seed(Strict):
    requests: int = Field(20, ge=0, le=500, description="Requests sent through the app before the change")
    direct: bool = Field(True, description="Also put test records straight into S3, DynamoDB and SQS")


class Config(Strict):
    terraform: str = Field(".", description="Folder with the Terraform code")
    variables: dict[str, Any] = {}
    packages: dict[str, str] = Field({}, description="Zip files to build first, as name: file or folder")
    seed: Seed = Seed()
    traffic: Traffic | None = None
    timeout_minutes: int = Field(10, ge=1, le=60, description="Limit for each Terraform command")


def parse(text: str) -> Config:
    try:
        return Config.model_validate(yaml.safe_load(text) or {})
    except yaml.YAMLError as error:
        raise CouldNotRehearse(f"{FILE} is not valid YAML: {error}") from error
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'file'}: {e['msg']}" for e in error.errors())
        raise CouldNotRehearse(f"{FILE} has a mistake. {problems}") from error
