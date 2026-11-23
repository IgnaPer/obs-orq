import asyncio

from conftest import user

from orqobs.adapters.claude import ClaudeAdapter
from orqobs.config import Config
from orqobs.tui import OrqobsApp


def test_tui_smoke(home):
    home.registry(1, "abcdef123456", status="busy")
    home.transcript("abcdef123456", [user("Arreglar el parser de fechas")])

    async def go():
        app = OrqobsApp([ClaudeAdapter(home.root, Config())], Config())
        async with app.run_test() as pilot:
            await pilot.pause(0.5)
            from textual.widgets import DataTable
            assert app.query_one(DataTable).row_count == 1
            await pilot.press("p")
            assert app.privacy is True
            await pilot.press("c")
            assert app.show_closed is True
            await pilot.press("q")

    asyncio.run(go())
