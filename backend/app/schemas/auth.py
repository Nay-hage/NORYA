from datetime import datetime

from pydantic import BaseModel, Field


class PairingChallengeResponse(BaseModel):
    pairing_code: str = Field(pattern=r"^\d{8}$")
    expires_at: datetime


class PairingClaimRequest(BaseModel):
    pairing_code: str = Field(min_length=8, max_length=9)
    device_name: str = Field(min_length=1, max_length=80)


class DeviceCredentialIssuedResponse(BaseModel):
    device_id: str
    device_name: str
    access_token: str
    token_type: str = "Bearer"
    permission: str
    credential_type: str
    created_at: datetime
    expires_at: datetime


class DeviceCredentialResponse(BaseModel):
    device_id: str
    device_name: str
    permission: str
    credential_type: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None


class DeviceCredentialsResponse(BaseModel):
    items: list[DeviceCredentialResponse]


class DeviceRevocationResponse(BaseModel):
    device_id: str
    revoked_at: datetime


class BrowserPairingRequest(BaseModel):
    pairing_code: str = Field(min_length=8, max_length=9)
    browser_name: str = Field(min_length=1, max_length=80)


class BrowserSessionResponse(BaseModel):
    authenticated: bool = True
    device_id: str
    device_name: str
    permission: str
    csrf_token: str
    created_at: datetime
    expires_at: datetime
    administrator: bool = False
    administrator_expires_at: datetime | None = None


class BrowserAdministratorElevateRequest(BaseModel):
    pairing_code: str = Field(min_length=8, max_length=9)


class BrowserLogoutResponse(BaseModel):
    authenticated: bool = False


class DashboardAuthConfigurationResponse(BaseModel):
    required: bool
    session_ttl_seconds: int = Field(gt=0)
    administrator_elevation_ttl_seconds: int = Field(gt=0)
