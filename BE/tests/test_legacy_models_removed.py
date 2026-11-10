"""Tests verifying removal of legacy ApiKeyRecord, UpstreamModelConfig, and related schemas."""

import pytest
import app.models
import app.models.auth
import app.schemas
import app.schemas.admin
import app.schemas.auth


def test_models_no_longer_export_legacy_records():
    # Verify ApiKeyRecord and UpstreamModelConfig are not in app.models
    assert not hasattr(app.models, "ApiKeyRecord")
    assert not hasattr(app.models, "UpstreamModelConfig")
    assert "ApiKeyRecord" not in app.models.__all__
    assert "UpstreamModelConfig" not in app.models.__all__

    # Verify they are also removed from app.models.auth
    assert not hasattr(app.models.auth, "ApiKeyRecord")
    assert not hasattr(app.models.auth, "UpstreamModelConfig")

    # Verify standard models still exist and are accessible
    assert hasattr(app.models, "User")
    assert hasattr(app.models, "AuthSessionRecord")
    assert hasattr(app.models, "UserLLMProvider")
    assert hasattr(app.models, "LLMProviderConfig")
    assert hasattr(app.models, "SystemTool")


def test_schemas_no_longer_export_legacy_schemas():
    # Verify removed admin schemas are not in app.schemas or app.schemas.admin
    removed_admin_schemas = [
        "CreateApiKeyRequest",
        "UpdateApiKeyRequest",
        "UpdateModelConfigRequest",
        "UpdateUpstreamSettingsRequest",
    ]
    for schema_name in removed_admin_schemas:
        assert not hasattr(app.schemas, schema_name)
        assert schema_name not in app.schemas.__all__
        assert not hasattr(app.schemas.admin, schema_name)

    # Verify removed auth schemas are not in app.schemas.auth
    assert not hasattr(app.schemas.auth, "CreatePersonalApiKeyRequest")

    # Verify core admin and auth schemas still exist
    assert hasattr(app.schemas, "AdminCreateUserRequest")
    assert hasattr(app.schemas, "AdminUpdateUserRequest")
    assert hasattr(app.schemas, "LoginRequest")
    assert hasattr(app.schemas, "RegisterRequest")
