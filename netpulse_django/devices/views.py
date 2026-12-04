from django.db.models import Count, Q
from django.shortcuts import render

from .models import Device


def dashboard(request):
    counts = Device.objects.aggregate(
        total=Count('pk'),
        online=Count('pk', filter=Q(status=Device.Status.ONLINE)),
        offline=Count('pk', filter=Q(status=Device.Status.OFFLINE)),
        locations=Count('location', distinct=True),
    )
    return render(request, 'devices/dashboard.html', counts)


def device_list(request):
    search_query = request.GET.get('q', '').strip()
    device_type = request.GET.get('device_type', '')
    status = request.GET.get('status', '')

    valid_types = {value for value, _ in Device.DeviceType.choices}
    valid_statuses = {value for value, _ in Device.Status.choices}
    if device_type not in valid_types:
        device_type = ''
    if status not in valid_statuses:
        status = ''

    devices = Device.objects.all()
    if search_query:
        devices = devices.filter(
            Q(device_name__icontains=search_query)
            | Q(device_id__icontains=search_query)
            | Q(ip_address__icontains=search_query)
            | Q(location__icontains=search_query)
        )
    if device_type:
        devices = devices.filter(device_type=device_type)
    if status:
        devices = devices.filter(status=status)

    return render(
        request,
        'devices/device_list.html',
        {
            'devices': devices.order_by('device_id'),
            'search_query': search_query,
            'selected_device_type': device_type,
            'selected_status': status,
            'device_types': Device.DeviceType.choices,
            'statuses': Device.Status.choices,
        },
    )
