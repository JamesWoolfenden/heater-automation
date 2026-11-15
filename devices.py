"""
Device controller for TP-Link Kasa and Tuya/SmartLife smart plugs
"""

import asyncio
import logging
from kasa import Discover
from tinytuya import OutletDevice

logger = logging.getLogger(__name__)


class DeviceController:
    def __init__(self, config):
        self.config = config
        self.kasa_devices = []
        self.tuya_devices = []

    async def initialize(self):
        """Initialize and discover all devices"""
        logger.info("Initializing devices...")

        if self.config.google_home_devices:
            logger.warning(
                "google_home_devices is set but Google Home is not supported "
                "(no local control API) - these entries are ignored"
            )

        if self.config.kasa_devices:
            await self._init_kasa_devices()

        if self.config.tuya_devices:
            self._init_tuya_devices()

        logger.info(f"Initialized {len(self.kasa_devices)} Kasa devices and {len(self.tuya_devices)} Tuya devices")

    async def _init_kasa_devices(self):
        """Discover the network once, then match configured names against it"""
        try:
            discovered = await Discover.discover()
            for dev in discovered.values():
                await dev.update()

            for device_name in self.config.kasa_devices:
                logger.info(f"Looking for Kasa device: {device_name}")
                matches = [d for d in discovered.values()
                           if device_name.lower() in d.alias.lower()]
                if not matches:
                    logger.warning(f"Kasa device not found: {device_name}")
                for dev in matches:
                    if dev not in self.kasa_devices:
                        self.kasa_devices.append(dev)
                        logger.info(f"Found Kasa device: {dev.alias} at {dev.host}")
        except Exception as e:
            logger.error(f"Error initializing Kasa devices: {e}")

    def _init_tuya_devices(self):
        """Initialize Tuya/SmartLife devices"""
        for device_config in self.config.tuya_devices:
            try:
                device = OutletDevice(
                    dev_id=device_config['device_id'],
                    address=device_config['ip_address'],
                    local_key=device_config['local_key'],
                    version=device_config.get('version', 3.3)
                )
                self.tuya_devices.append({
                    'name': device_config['name'],
                    'device': device
                })
                logger.info(f"Initialized Tuya device: {device_config['name']}")
            except Exception as e:
                logger.error(f"Error initializing Tuya device {device_config.get('name')}: {e}")

    async def any_on(self):
        """Return True if any device is currently on (used to sync state at startup)"""
        for device in self.kasa_devices:
            try:
                await device.update()
                if device.is_on:
                    return True
            except Exception as e:
                logger.error(f"Error reading state of Kasa device {device.alias}: {e}")

        for item in self.tuya_devices:
            try:
                status = await asyncio.to_thread(item['device'].status)
                if status.get('dps', {}).get('1'):
                    return True
            except Exception as e:
                logger.error(f"Error reading state of Tuya device {item['name']}: {e}")
        return False

    async def turn_on_all(self):
        """Turn on all heater devices. Returns True only if every device succeeded."""
        return await self._set_all(True)

    async def turn_off_all(self):
        """Turn off all heater devices. Returns True only if every device succeeded."""
        return await self._set_all(False)

    async def _set_all(self, on):
        word = "ON" if on else "OFF"
        logger.info(f"Turning {word} all heater devices...")
        ok = True

        for device in self.kasa_devices:
            try:
                await (device.turn_on() if on else device.turn_off())
                logger.info(f"Turned {word}: {device.alias}")
            except Exception as e:
                ok = False
                logger.error(f"Error turning {word} Kasa device {device.alias}: {e}")

        for item in self.tuya_devices:
            try:
                fn = item['device'].turn_on if on else item['device'].turn_off
                # tinytuya is blocking; run it off the event loop
                result = await asyncio.to_thread(fn)
                if isinstance(result, dict) and 'Error' in result:
                    raise RuntimeError(result.get('Error'))
                logger.info(f"Turned {word}: {item['name']}")
            except Exception as e:
                ok = False
                logger.error(f"Error turning {word} Tuya device {item['name']}: {e}")

        return ok
