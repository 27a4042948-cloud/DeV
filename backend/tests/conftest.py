import os
os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="ap-southeast-1", TABLE_PREFIX="test-")
os.environ.pop("DYNAMODB_ENDPOINT", None)

import pytest
from moto import mock_aws
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1])) 

from app import repo, bootstrap
from App import repo, bootstrap


@pytest.fixture(scope="session", autouse=True)
def dynamo():
    with mock_aws():  # DynamoDB giả lập trong bộ nhớ, không cần Docker/AWS
        repo.reset_clients()
        bootstrap.create_tables()
        bootstrap.seed()
        yield
