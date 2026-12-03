"""Seed the local NetPulse database with the 15 demo devices."""

from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.models import DeviceCreate, DeviceStatus, DeviceType
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService

DEVICES: tuple[tuple[str, DeviceType, str, DeviceStatus], ...] = (
    ("Cisco-Core-Router-01", "router", "192.168.60.11", "online"),
    ("Branch-Router-02", "router", "192.168.60.12", "offline"),
    ("Office-Router-03", "router", "192.168.60.13", "online"),
    ("Edge-Router-04", "router", "192.168.60.14", "online"),
    ("Lab-Router-05", "router", "192.168.60.15", "offline"),
    ("Cisco-Edge-Switch-01", "switch", "10.20.60.21", "online"),
    ("Floor-Switch-02", "switch", "10.20.60.22", "online"),
    ("Branch-Switch-03", "switch", "10.20.60.23", "offline"),
    ("Lab-Switch-04", "switch", "10.20.60.24", "online"),
    ("Access-Switch-05", "switch", "10.20.60.25", "online"),
    ("App-Server-01", "server", "172.16.60.31", "online"),
    ("Database-Server-02", "server", "172.16.60.32", "online"),
    ("Backup-Server-03", "server", "172.16.60.33", "offline"),
    ("File-Server-04", "server", "172.16.60.34", "online"),
    ("Monitoring-Server-05", "server", "172.16.60.35", "online"),
)


def seed_devices(session: Session) -> tuple[int, int]:
    repository = SQLAlchemyDeviceRepository(session)
    service = DeviceService(repository)
    existing = repository.list_devices()
    existing_ids = {device.device_id for device in existing}
    existing_names = {device.name for device in existing}
    existing_ips = {str(device.ip_address) for device in existing}
    inserted = 0
    skipped = 0

    for name, device_type, ip_address, status in DEVICES:
        if (
            name in existing_ids
            or name in existing_names
            or ip_address in existing_ips
        ):
            skipped += 1
            continue

        service.register(
            DeviceCreate(
                device_id=name,
                name=name,
                device_type=device_type,
                ip_address=ip_address,
                status=status,
            )
        )
        existing_ids.add(name)
        existing_names.add(name)
        existing_ips.add(ip_address)
        inserted += 1

    return inserted, skipped


def main() -> None:
    with SessionLocal.begin() as session:
        inserted, skipped = seed_devices(session)
    print(
        "Inserted {0} devices; skipped {1} existing devices.".format(
            inserted, skipped
        )
    )


if __name__ == "__main__":
    main()
