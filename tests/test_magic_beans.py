"""Harvest regressions; Discord is stubbed so no bot or connection is needed."""
import asyncio
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch


def identity_decorator(**kwargs):
    return lambda function: function


def load_cog():
    discord = types.ModuleType("discord")
    discord.ApplicationContext = object
    discord.slash_command = identity_decorator
    ext = types.ModuleType("discord.ext")
    ext.commands = types.SimpleNamespace(Cog=object)
    ext.tasks = types.SimpleNamespace(loop=identity_decorator)
    spec = importlib.util.spec_from_file_location(
        "magic_beans_under_test",
        Path(__file__).resolve().parents[1] / "src/cogs/magic_beans.py",
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"discord": discord, "discord.ext": ext}):
        spec.loader.exec_module(module)
    return module


module = load_cog()


class HarvestTests(unittest.TestCase):
    def test_all_rarities_and_sizes_award_positive_integers(self):
        for rarity in range(1, 11):
            for size in ("", "Tiny ", "Large ", "Giant "):
                with self.subTest(rarity=rarity, size=size):
                    cog = module.MagicBeans.__new__(module.MagicBeans)
                    cog.planted = [{
                        "guild": 1, "channel": 2, "member": 3,
                        "time": (datetime.now() - timedelta(hours=1)).isoformat(),
                        "rarity": rarity,
                    }]
                    cog.inventory = {}
                    cog.bean_data = {"Planted": cog.planted, "Inventory": cog.inventory}
                    channel = types.SimpleNamespace(send=AsyncMock())
                    member = types.SimpleNamespace(id=3, mention="@grower")
                    guild = types.SimpleNamespace(
                        fetch_channel=AsyncMock(return_value=channel),
                        fetch_member=AsyncMock(return_value=member),
                    )
                    cog.bot = types.SimpleNamespace(fetch_guild=AsyncMock(return_value=guild))
                    cog.save_data = AsyncMock()
                    with patch.object(module.random, "choice", side_effect=lambda options: size if size in options else options[0]):
                        asyncio.run(cog.bean_loop())
                    item, count = next(iter(cog.inventory["3"].items()))
                    self.assertIs(type(count), int)
                    self.assertGreaterEqual(count, 1)
                    self.assertIn(f"You got {count} of them.", channel.send.call_args.args[0])
                    if rarity == 10:
                        self.assertEqual((item, count), ("golden egg", 1))
                        self.assertIn("Giant bean stalk!", channel.send.call_args.args[0])

    def test_existing_inventory_normalizes_and_preserves_totals(self):
        cog = module.MagicBeans.__new__(module.MagicBeans)
        data = {"Planted": [], "Inventory": {"3": {
            cog.golden_egg_legacy_name: 2,
            "golden egg": 1,
            "banana": 2.0,
            "onion": 4,
        }}}
        with tempfile.TemporaryDirectory() as directory:
            cog.file_path = str(Path(directory) / "beans.json")
            Path(cog.file_path).write_text(json.dumps(data))
            cog.read_data()
            expected = {"golden egg": 3, "banana": 2, "onion": 4}
            self.assertEqual(cog.bean_data["Inventory"]["3"], expected)
            self.assertIs(type(cog.bean_data["Inventory"]["3"]["banana"]), int)
            asyncio.run(cog.save_data())
            cog.read_data()
            self.assertEqual(cog.bean_data["Inventory"]["3"], expected)
            cog.inventory = cog.bean_data["Inventory"]
            ctx = types.SimpleNamespace(author=types.SimpleNamespace(id=3), respond=AsyncMock())
            asyncio.run(cog.slash_inventory(ctx))
            message = ctx.respond.call_args.args[0]
            self.assertIn("- golden egg: 3\n", message)
            self.assertIn("- banana: 2\n", message)
            self.assertNotIn("Giant bean stalk", message)


if __name__ == "__main__":
    unittest.main()
