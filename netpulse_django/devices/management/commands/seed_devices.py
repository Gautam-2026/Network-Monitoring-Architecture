from django.core.management.base import BaseCommand
from django.db import transaction

from devices.models import Device


DEVICES = (
    {
        'device_id': 'RTR-CHN-001',
        'device_name': 'Chennai Core Edge Router',
        'device_type': Device.DeviceType.ROUTER,
        'ip_address': '10.44.0.1',
        'status': Device.Status.ONLINE,
        'location': 'Chennai',
    },
    {
        'device_id': 'RTR-BLR-002',
        'device_name': 'Bengaluru Branch Gateway',
        'device_type': Device.DeviceType.ROUTER,
        'ip_address': '10.44.0.2',
        'status': Device.Status.ONLINE,
        'location': 'Bengaluru',
    },
    {
        'device_id': 'RTR-HYD-003',
        'device_name': 'Hyderabad WAN Router',
        'device_type': Device.DeviceType.ROUTER,
        'ip_address': '10.44.0.3',
        'status': Device.Status.OFFLINE,
        'location': 'Hyderabad',
    },
    {
        'device_id': 'RTR-CBE-004',
        'device_name': 'Coimbatore Distribution Router',
        'device_type': Device.DeviceType.ROUTER,
        'ip_address': '10.44.0.4',
        'status': Device.Status.ONLINE,
        'location': 'Coimbatore',
    },
    {
        'device_id': 'RTR-MUM-005',
        'device_name': 'Mumbai Internet Gateway',
        'device_type': Device.DeviceType.ROUTER,
        'ip_address': '10.44.0.5',
        'status': Device.Status.ONLINE,
        'location': 'Mumbai',
    },
    {
        'device_id': 'SWT-CHN-001',
        'device_name': 'Chennai Campus Access Switch',
        'device_type': Device.DeviceType.SWITCH,
        'ip_address': '10.44.0.6',
        'status': Device.Status.ONLINE,
        'location': 'Chennai',
    },
    {
        'device_id': 'SWT-BLR-002',
        'device_name': 'Bengaluru Office Distribution Switch',
        'device_type': Device.DeviceType.SWITCH,
        'ip_address': '10.44.0.7',
        'status': Device.Status.OFFLINE,
        'location': 'Bengaluru',
    },
    {
        'device_id': 'SWT-HYD-003',
        'device_name': 'Hyderabad Lab Access Switch',
        'device_type': Device.DeviceType.SWITCH,
        'ip_address': '10.44.0.8',
        'status': Device.Status.ONLINE,
        'location': 'Hyderabad',
    },
    {
        'device_id': 'SWT-CBE-004',
        'device_name': 'Coimbatore Office Core Switch',
        'device_type': Device.DeviceType.SWITCH,
        'ip_address': '10.44.0.9',
        'status': Device.Status.ONLINE,
        'location': 'Coimbatore',
    },
    {
        'device_id': 'SWT-MUM-005',
        'device_name': 'Mumbai Data Center Aggregation Switch',
        'device_type': Device.DeviceType.SWITCH,
        'ip_address': '10.44.0.10',
        'status': Device.Status.ONLINE,
        'location': 'Mumbai',
    },
    {
        'device_id': 'SRV-CHN-001',
        'device_name': 'Chennai Monitoring Application Server',
        'device_type': Device.DeviceType.SERVER,
        'ip_address': '10.44.0.11',
        'status': Device.Status.OFFLINE,
        'location': 'Chennai',
    },
    {
        'device_id': 'SRV-BLR-002',
        'device_name': 'Bengaluru Directory Server',
        'device_type': Device.DeviceType.SERVER,
        'ip_address': '10.44.0.12',
        'status': Device.Status.ONLINE,
        'location': 'Bengaluru',
    },
    {
        'device_id': 'SRV-HYD-003',
        'device_name': 'Hyderabad Backup Server',
        'device_type': Device.DeviceType.SERVER,
        'ip_address': '10.44.0.13',
        'status': Device.Status.ONLINE,
        'location': 'Hyderabad',
    },
    {
        'device_id': 'SRV-CBE-004',
        'device_name': 'Coimbatore File Services Server',
        'device_type': Device.DeviceType.SERVER,
        'ip_address': '10.44.0.14',
        'status': Device.Status.OFFLINE,
        'location': 'Coimbatore',
    },
    {
        'device_id': 'SRV-MUM-005',
        'device_name': 'Mumbai Database Server',
        'device_type': Device.DeviceType.SERVER,
        'ip_address': '10.44.0.15',
        'status': Device.Status.ONLINE,
        'location': 'Mumbai',
    },
)


class Command(BaseCommand):
    help = 'Create the predefined NetPulse devices without changing existing records.'

    def handle(self, *args, **options):
        created_count = 0
        existing_count = 0

        with transaction.atomic():
            for device_data in DEVICES:
                _, created = Device.objects.get_or_create(
                    device_id=device_data['device_id'],
                    defaults={
                        key: value
                        for key, value in device_data.items()
                        if key != 'device_id'
                    },
                )
                if created:
                    created_count += 1
                else:
                    existing_count += 1

        self.stdout.write(f'Created devices: {created_count}')
        self.stdout.write(f'Already existing: {existing_count}')
        self.stdout.write(f'Current total devices: {Device.objects.count()}')
