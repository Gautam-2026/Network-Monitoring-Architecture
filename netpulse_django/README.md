# NetPulse Django

This is an independent Django implementation of the NetPulse network-monitoring
scenario. It uses its own SQLite database at `db.sqlite3` in this project folder
and does not connect to the separate NetPulse application or database.

## Requirements and setup

Python 3.13.17 was available when this project was created. From the existing
workspace root in Windows PowerShell, enter the project folder and create the
virtual environment if it does not already exist:

```powershell
cd .\netpulse_django
python --version
python -m venv .venv
```

Activate the environment and install dependencies:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks activation, allow it for the current PowerShell process
only, then retry:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1
```

To leave the environment later, run `deactivate`.

## Database and migrations

The project uses Django's default independent SQLite database. Create migration
files and apply them with:

```powershell
python manage.py makemigrations
python manage.py migrate
```

Check model/migration consistency and inspect the app migration state with:

```powershell
python manage.py makemigrations --check --dry-run
python manage.py showmigrations devices
python manage.py check
```

## Device model and Django ORM

The `Device` model stores a unique device ID, name, type (Router, Switch, or
Server), IP address, status (Online by default, or Offline), location, and
creation timestamp. For example, in the Django shell:

```powershell
python manage.py shell
```

```python
from devices.models import Device

device = Device.objects.create(
    device_id="RTR-001",
    device_name="Core Router",
    device_type=Device.DeviceType.ROUTER,
    ip_address="192.0.2.1",
    location="Data Center",
)
Device.objects.filter(status=Device.Status.ONLINE)
device.status = Device.Status.OFFLINE
device.save()
```

For read-only inventory queries, Django's ORM maps model operations to SQL:
`all()` builds a `SELECT`, `count()` returns a database count, and `filter()`
adds `WHERE` conditions. QuerySets are lazy until evaluated.

```python
Device.objects.all()
Device.objects.count()
Device.objects.filter(status=Device.Status.ONLINE)
Device.objects.filter(device_type=Device.DeviceType.ROUTER)
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="database")
```

## Seed example devices

Create the 15 predefined example devices with:

```powershell
python manage.py seed_devices
```

The command uses each unique device ID to create only missing examples. It does
not update or delete existing records and reports created, already-existing,
and current-total counts. With an otherwise empty database, the dashboard shows
15 devices (5 Routers, 5 Switches, 5 Servers), 11 Online, 4 Offline, and 5
locations: Chennai, Bengaluru, Hyderabad, Coimbatore, and Mumbai. If you have
other records, dashboard totals reflect all records in the database.

## Admin site

Create an administrator interactively; Django will prompt for a username, email,
and password. Do not put credentials in source code:

```powershell
python manage.py createsuperuser
```

Start the development server on port 8085 and open
`http://127.0.0.1:8085/`:

```powershell
python manage.py runserver 8085
```

The server-rendered frontend provides:

- `/` — dashboard counts for total, online, offline, and distinct locations,
  calculated from the database.
- `/devices/` — searchable and filterable inventory. Search accepts device name,
  ID, IP address, or location; type and status filters can be combined. Applying
  and clearing filters are GET requests and do not modify device records.
- `/admin/` — the existing Django Admin. The inventory's **Add device** link
  opens the registered Device creation form.

The request follows Django's MTV flow: **browser -> URL -> view -> model/ORM ->
SQLite -> template -> browser**. The URL dispatcher routes the request to a
view, the view reads data through the model/ORM and SQLite, then renders a
template for the browser.

The registered Device admin continues to provide the default add, view, change,
and delete workflows, with device ID/name/type/IP/status/location columns,
search by ID/name/IP, filters by type/status, and device-ID ordering.

## Screenshot checklist

- Dashboard at `/` showing the database's current totals.
- Inventory at `/devices/` showing device columns and responsive table layout.
- Inventory search result and combined status/type filter result.
- Django Admin device list showing search and type/status filters.
- **Add device** link opening the Django Admin device creation page.

## Tests

Run the app tests with:

```powershell
python manage.py test devices
```
