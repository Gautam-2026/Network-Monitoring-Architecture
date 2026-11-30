"""Demonstrate CRUD using an isolated temporary SQLite database."""

from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.db.models import DeviceRow


def main() -> None:
    with TemporaryDirectory(prefix="netpulse-crud-") as directory:
        url = URL.create("sqlite", database=str(Path(directory) / "demo.db"))
        engine = create_engine(url)
        try:
            DeviceRow.__table__.create(bind=engine)
            with Session(engine) as session:
                device = DeviceRow(
                    device_id="DEMO-101",
                    name="Demo Router",
                    device_type="router",
                    ip_address="192.168.10.1",
                    status="online",
                )
                session.add(device)
                session.commit()
                print(f"Create: registered {device.device_id} as {device.status}.")

                found = session.scalar(
                    select(DeviceRow).where(DeviceRow.device_id == "DEMO-101")
                )
                if found is None:
                    raise RuntimeError("The created device could not be found.")
                print(f"Read: found {found.device_id}, status {found.status}.")

                found.status = "offline"
                session.commit()
                print(f"Update: changed {found.device_id} to {found.status}.")

                session.delete(found)
                session.commit()
                if session.get(DeviceRow, "DEMO-101") is not None:
                    raise RuntimeError("The device was not deleted.")
                print("Delete: removed DEMO-101 from the temporary database.")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
