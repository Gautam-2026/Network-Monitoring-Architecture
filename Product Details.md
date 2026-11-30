# Product Details

## What NetPulse is

NetPulse is a simple tool for IT operations teams to keep a record of network equipment and its current status. It covers routers, switches, and servers.

## Who it is for

It is for the people responsible for keeping track of an organization's network equipment and noticing when a device is marked as unavailable.

## What a team member can do

- Register a device with a unique ID, name, category, network address, and status.
- View all registered devices or look up one device.
- View a summary of the total devices, how many are online or offline, and the device categories in use.
- Run a simulated reachability check for a registered device.
- Change a device's status to online or offline.
- View alerts recorded when devices go offline or come back online.
- Check whether NetPulse itself is running.

## Device details and rules

- **Device ID:** identifies a device; the same ID cannot be registered twice.
- **Name:** a name that helps the team recognize the device.
- **Category:** router, switch, or server.
- **Network address:** a valid IPv4 address, such as `192.168.10.1`.
- **Status:** online or offline. A new device is online by default if no status is supplied.

A device must be registered before its details can be viewed individually or its status changed. This version does not provide a way to delete a device or change its other details after registration.
The ID `summary` cannot be looked up individually because that address displays the device summary.

## How alerts work

NetPulse records an alert when a device changes from online to offline or from offline to online. The alert identifies the device, describes the change, and includes the time it was recorded in UTC.

- Registering a device does not create an alert, regardless of its initial status.
- Repeating its current status does not create a duplicate alert.
- Each later change between online and offline creates another alert.

## Simulated reachability check

The check always reports a registered device as reachable and clearly marks the result as simulated, even if the device's saved status is offline. It does not contact the device, change its status, or create an alert. An unregistered device cannot be checked.

## Health check

`/health` is a simple way to check whether NetPulse is responding. A successful response says `{"status": "ok"}`. This checks NetPulse itself; it does not check whether any registered device is online or verify that every feature is working.

## Example

An IT team registers a branch router as online. When the team learns it is offline, they update its status in NetPulse, which records an alert. When the team later marks it online again, NetPulse records a second alert. Both appear in the alert list.

## Persistence and durability

Device records and alerts are persisted in a local SQLite database. They survive server restarts and power outages. Each request receives its own database session that commits successfully or rolls back atomically if an error occurs; a device status change and its alert are stored together or not at all.

## What this version does not do

This is a small learning project, not a finished monitoring service. Team members update statuses themselves; NetPulse does not connect to equipment or detect outages automatically. Alerts are recorded in NetPulse, not sent as external notifications. External users cannot delete devices or modify them after registration. This version does not support multiple monitoring sites, clustering, or remote database servers.
