"""Pydantic request and response models for NetPulse."""

from datetime import datetime
from ipaddress import IPv4Address
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

DeviceType = Literal["router", "switch", "server"]
DeviceStatus = Literal["online", "offline"]


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "Branch Router",
                    "device_type": "router",
                    "ip_address": "192.168.10.1",
                    "status": "online",
                }
            ]
        }
    )

    device_id: str
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus = "online"


class DeviceResponse(BaseModel):
    device_id: str
    name: str
    device_type: DeviceType
    ip_address: IPv4Address
    status: DeviceStatus


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[DeviceType]


class DeviceTypeAnalytics(BaseModel):
    device_type: str
    count: int


class DeviceStatusAnalytics(BaseModel):
    status: str
    count: int


class DeviceAlertAnalytics(BaseModel):
    device_id: str
    name: str
    alert_count: int


class LatestDeviceAlert(BaseModel):
    id: int
    device_id: str
    name: str
    message: str
    timestamp: datetime


class DeviceAnalyticsResponse(BaseModel):
    total_devices: int
    online_devices: int
    offline_devices: int
    devices_by_type: list[DeviceTypeAnalytics]
    devices_by_status: list[DeviceStatusAnalytics]
    total_alerts: int
    alert_counts_per_device: list[DeviceAlertAnalytics]
    repeated_alert_devices: list[DeviceAlertAnalytics]
    latest_alerts: list[LatestDeviceAlert]


class DeviceProbeResponse(BaseModel):
    device_id: str
    reachable: bool
    simulated: bool


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}]}
    )

    status: DeviceStatus


class AlertResponse(BaseModel):
    device_id: str
    message: str
    timestamp: datetime
