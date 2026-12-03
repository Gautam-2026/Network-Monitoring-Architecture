from sqlalchemy.orm import Session

from app.db.models import DeviceRow
from scripts.seed_devices import DEVICES, seed_devices


def test_seed_devices_is_idempotent_and_preserves_dataset(sqlite_engine):
    with Session(sqlite_engine) as session:
        assert seed_devices(session) == (15, 0)
        session.commit()

    with Session(sqlite_engine) as session:
        assert seed_devices(session) == (0, 15)
        stored = session.query(DeviceRow).order_by(DeviceRow.device_id).all()

    assert len(stored) == len(DEVICES)
    assert [
        (row.device_id, row.name, row.device_type, row.ip_address, row.status)
        for row in stored
    ] == sorted(
        [
            (name, name, device_type, ip_address, status)
            for name, device_type, ip_address, status in DEVICES
        ]
    )


def test_seed_devices_skips_existing_ip_without_overwriting(sqlite_engine):
    with Session(sqlite_engine) as session:
        unrelated = DeviceRow(
            device_id="UNRELATED-DEVICE",
            name="Unrelated Device",
            device_type="server",
            ip_address=DEVICES[0][2],
            status="offline",
        )
        session.add(unrelated)
        session.commit()

    with Session(sqlite_engine) as session:
        assert seed_devices(session) == (14, 1)
        session.commit()
        stored = session.get(DeviceRow, "UNRELATED-DEVICE")

    assert stored is not None
    assert stored.name == "Unrelated Device"
    assert stored.ip_address == DEVICES[0][2]
    assert stored.status == "offline"
