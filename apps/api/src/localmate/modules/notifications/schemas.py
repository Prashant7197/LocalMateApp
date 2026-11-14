from pydantic import BaseModel


class PreferenceWrite(BaseModel):
    event_type: str
    in_app: bool = True
    push: bool = True
    email: bool = True
    sms: bool = False


class PreferenceResponse(PreferenceWrite):
    pass


class DeviceCreate(BaseModel):
    provider: str
    token: str
