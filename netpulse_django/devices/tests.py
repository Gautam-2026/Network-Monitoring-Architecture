from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .admin import DeviceAdmin
from .models import Device


class DeviceModelTests(TestCase):
    def make_device(self, **overrides):
        values = {
            'device_id': 'RTR-001',
            'device_name': 'Core Router',
            'device_type': Device.DeviceType.ROUTER,
            'ip_address': '192.0.2.1',
            'location': 'Data Center',
        }
        values.update(overrides)
        return Device.objects.create(**values)

    def test_status_defaults_to_online_and_created_at_is_set(self):
        device = self.make_device()

        self.assertEqual(device.status, Device.Status.ONLINE)
        self.assertIsNotNone(device.created_at)

    def test_device_id_must_be_unique(self):
        self.make_device()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_device(device_name='Duplicate ID')

    def test_string_representation_includes_id_and_name(self):
        device = self.make_device()

        self.assertEqual(str(device), 'RTR-001 - Core Router')


class DeviceAdminTests(TestCase):
    def test_device_is_registered_with_expected_admin_options(self):
        self.assertTrue(admin.site.is_registered(Device))

        model_admin = admin.site._registry[Device]
        self.assertIsInstance(model_admin, DeviceAdmin)
        self.assertEqual(
            model_admin.list_display,
            (
                'device_id',
                'device_name',
                'device_type',
                'ip_address',
                'status',
                'location',
            ),
        )
        self.assertEqual(model_admin.search_fields, ('device_id', 'device_name', 'ip_address'))
        self.assertEqual(model_admin.list_filter, ('device_type', 'status'))
        self.assertEqual(model_admin.ordering, ('device_id',))


class DevicePageTests(TestCase):
    def setUp(self):
        self.router = Device.objects.create(
            device_id='RTR-001',
            device_name='Core Router',
            device_type=Device.DeviceType.ROUTER,
            ip_address='192.0.2.1',
            status=Device.Status.ONLINE,
            location='North Campus',
        )
        self.switch = Device.objects.create(
            device_id='SWT-002',
            device_name='Floor Switch',
            device_type=Device.DeviceType.SWITCH,
            ip_address='192.0.2.2',
            status=Device.Status.OFFLINE,
            location='South Campus',
        )
        self.server = Device.objects.create(
            device_id='SRV-003',
            device_name='Backup Server',
            device_type=Device.DeviceType.SERVER,
            ip_address='192.0.2.3',
            status=Device.Status.ONLINE,
            location='North Campus',
        )

    def test_dashboard_shows_dynamic_device_and_location_counts(self):
        response = self.client.get(reverse('devices:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total'], 3)
        self.assertEqual(response.context['online'], 2)
        self.assertEqual(response.context['offline'], 1)
        self.assertEqual(response.context['locations'], 2)

    def test_inventory_lists_device_fields(self):
        response = self.client.get(reverse('devices:device_list'))

        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context['devices'],
            ['RTR-001 - Core Router', 'SRV-003 - Backup Server', 'SWT-002 - Floor Switch'],
            transform=str,
        )
        self.assertContains(response, '192.0.2.1')
        self.assertContains(response, 'North Campus')
        self.assertContains(response, 'Device ID')

    def test_search_matches_name_id_ip_or_location(self):
        for term, expected in (
            ('Core Router', self.router),
            ('SWT-002', self.switch),
            ('192.0.2.3', self.server),
            ('South Campus', self.switch),
        ):
            with self.subTest(term=term):
                response = self.client.get(reverse('devices:device_list'), {'q': term})
                self.assertEqual(list(response.context['devices']), [expected])

    def test_device_type_and_status_filters_can_be_combined(self):
        response = self.client.get(
            reverse('devices:device_list'),
            {'device_type': Device.DeviceType.ROUTER, 'status': Device.Status.ONLINE},
        )

        self.assertEqual(list(response.context['devices']), [self.router])
        self.assertEqual(response.context['selected_device_type'], Device.DeviceType.ROUTER)
        self.assertEqual(response.context['selected_status'], Device.Status.ONLINE)

    def test_invalid_filter_values_are_ignored(self):
        response = self.client.get(
            reverse('devices:device_list'),
            {'device_type': '<script>', 'status': 'unknown'},
        )

        self.assertEqual(response.context['devices'].count(), 3)
        self.assertEqual(response.context['selected_device_type'], '')
        self.assertEqual(response.context['selected_status'], '')
        self.assertNotContains(response, '<script>', html=False)

    def test_empty_inventory_has_an_empty_state(self):
        Device.objects.all().delete()

        response = self.client.get(reverse('devices:device_list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['devices'].count(), 0)
        self.assertContains(response, 'No devices found')

    def test_add_device_link_uses_admin_add_route(self):
        response = self.client.get(reverse('devices:device_list'))

        self.assertContains(response, reverse('admin:devices_device_add'))


class SeedDevicesCommandTests(TestCase):
    def run_seed_command(self):
        output = StringIO()
        call_command('seed_devices', stdout=output)
        return output.getvalue()

    def test_seed_command_is_idempotent_and_reports_counts(self):
        first_output = self.run_seed_command()
        second_output = self.run_seed_command()

        self.assertIn('Created devices: 15', first_output)
        self.assertIn('Already existing: 0', first_output)
        self.assertIn('Current total devices: 15', first_output)
        self.assertIn('Created devices: 0', second_output)
        self.assertIn('Already existing: 15', second_output)
        self.assertIn('Current total devices: 15', second_output)
        self.assertEqual(Device.objects.count(), 15)

    def test_seed_preserves_existing_learner_records(self):
        learner_device = Device.objects.create(
            device_id='LEARNER-001',
            device_name='Learner Custom Firewall',
            device_type=Device.DeviceType.ROUTER,
            ip_address='10.99.0.1',
            status=Device.Status.OFFLINE,
            location='Learner Lab',
        )

        output = self.run_seed_command()

        learner_device.refresh_from_db()
        self.assertEqual(learner_device.device_name, 'Learner Custom Firewall')
        self.assertEqual(learner_device.status, Device.Status.OFFLINE)
        self.assertEqual(learner_device.location, 'Learner Lab')
        self.assertIn('Created devices: 15', output)
        self.assertIn('Already existing: 0', output)
        self.assertIn('Current total devices: 16', output)

    def test_seeded_data_has_expected_distribution_and_locations(self):
        self.run_seed_command()

        self.assertEqual(Device.objects.count(), 15)
        self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.ROUTER).count(), 5)
        self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.SWITCH).count(), 5)
        self.assertEqual(Device.objects.filter(device_type=Device.DeviceType.SERVER).count(), 5)
        self.assertEqual(Device.objects.filter(status=Device.Status.ONLINE).count(), 11)
        self.assertEqual(Device.objects.filter(status=Device.Status.OFFLINE).count(), 4)
        self.assertEqual(Device.objects.values('location').distinct().count(), 5)

    def test_seeded_data_supports_orm_and_inventory_filters(self):
        self.run_seed_command()

        self.assertEqual(Device.objects.filter(location='Chennai').count(), 3)
        self.assertEqual(
            Device.objects.filter(device_name__icontains='database').count(),
            1,
        )

        for params, expected_ids in (
            ({'status': Device.Status.OFFLINE}, 4),
            ({'device_type': Device.DeviceType.SERVER}, 5),
            ({'q': 'Chennai'}, 3),
        ):
            with self.subTest(params=params):
                response = self.client.get(reverse('devices:device_list'), params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context['devices'].count(), expected_ids)

        dashboard = self.client.get(reverse('devices:dashboard'))
        self.assertEqual(dashboard.context['total'], 15)
        self.assertEqual(dashboard.context['online'], 11)
        self.assertEqual(dashboard.context['offline'], 4)
        self.assertEqual(dashboard.context['locations'], 5)


class SeededDeviceAdminTests(TestCase):
    def setUp(self):
        call_command('seed_devices', stdout=StringIO())
        user_model = get_user_model()
        self.admin_user = user_model.objects.create_superuser(
            username='test-admin',
            email='test-admin@example.com',
            password='test-password',
        )
        self.client.force_login(self.admin_user)
        self.changelist_url = reverse('admin:devices_device_changelist')

    def test_admin_search_finds_seeded_device(self):
        response = self.client.get(self.changelist_url, {'q': 'Chennai Core Edge Router'})

        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context['cl'].result_list,
            ['RTR-CHN-001 - Chennai Core Edge Router'],
            transform=str,
        )

    def test_admin_type_and_status_filters_work(self):
        response = self.client.get(
            self.changelist_url,
            {'device_type__exact': Device.DeviceType.ROUTER, 'status__exact': Device.Status.OFFLINE},
        )

        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context['cl'].result_list,
            ['RTR-HYD-003 - Hyderabad WAN Router'],
            transform=str,
        )
