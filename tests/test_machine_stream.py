import asyncio
import unittest
from src.transport.mqtt import MQTTStream


class MachineStream(unittest.IsolatedAsyncioTestCase):
    async def test_all_fields_isolated_by_machine(self):
        bridge = MQTTStream()
        stream = bridge.points(1, None)
        task = asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        bridge._dispatch("2", "current_a", {"t": 1})
        bridge._dispatch("1", "load_pct", {"t": 2})
        bridge._dispatch("1", "speed_rpm", {"t": 3})
        self.assertEqual(await asyncio.wait_for(task, 1), {"field":"load_pct","point":{"t":2}})
        self.assertEqual(await asyncio.wait_for(anext(stream), 1), {"field":"speed_rpm","point":{"t":3}})
        await stream.aclose()
        self.assertFalse(bridge.subscribers)
