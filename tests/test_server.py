"""The web server: what a page is sent, and when the meter stream runs."""

from __future__ import annotations

import json
from typing import Any

import pytest
from aiohttp.test_utils import TestClient, TestServer

from hyperion_roomview.server import RoomView

from .fakes import FakeStream, quiet, wait_until


class FakeHyperion:
    """The processor: a fake meter stream, and a state connection that never comes up."""

    def __init__(self) -> None:
        self.meters = FakeStream()

    async def open(self) -> None: ...

    async def close(self) -> None: ...

    async def open_state(self) -> Any:
        raise ConnectionError("no state in these tests")

    def open_meters(self, body: bytes) -> FakeStream:
        return self.meters(body)


@pytest.fixture
async def setup():
    hyperion = FakeHyperion()
    room = RoomView(hyperion, stop_after=0.05)  # type: ignore[arg-type]
    room.meters._reconnect_min = 0.01  # quick retries for the tests
    client = TestClient(TestServer(room.app()))
    await client.start_server()
    yield hyperion, room, client
    await client.close()


async def next_of(page, kind: str) -> dict:
    while True:
        message = json.loads((await page.receive()).data)
        if message["type"] == kind:
            return message


async def test_the_page_is_served(setup) -> None:
    _, _, client = setup
    response = await client.get("/")
    assert response.status == 200
    assert "Hyperion Room View" in await response.text()
    assert (await client.get("/static/app.js")).status == 200


async def test_a_page_gets_the_outputs_then_readings(setup) -> None:
    hyperion, _, client = setup
    page = await client.ws_connect("/ws")
    outputs = await next_of(page, "outputs")
    assert len(outputs["outputs"]) == 20

    await wait_until(lambda: hyperion.meters.opened)
    hyperion.meters.send(quiet(ch4=-12))
    levels = await next_of(page, "levels")
    assert levels["levels"][3] == -12
    assert len(levels["peaks"]) == 20 and len(levels["clipping"]) == 20
    await page.close()


async def test_the_meters_only_run_while_a_page_is_open(setup) -> None:
    hyperion, room, client = setup
    assert not room.meters.running

    page = await client.ws_connect("/ws")
    await wait_until(lambda: hyperion.meters.opened)
    await page.close()
    await wait_until(lambda: hyperion.meters.closed)
    assert not room.meters.running


async def test_reset_peaks_from_a_page(setup) -> None:
    hyperion, room, client = setup
    page = await client.ws_connect("/ws")
    await wait_until(lambda: hyperion.meters.opened)
    hyperion.meters.send(quiet(ch1=-5))
    assert (await next_of(page, "levels"))["peaks"][0] == -5

    await page.send_str(json.dumps({"type": "reset_peaks"}))
    await wait_until(lambda: room.meters._peaks[0] == -96)
    hyperion.meters.send(quiet(ch1=-30))
    assert (await next_of(page, "levels"))["peaks"][0] == -30
    await page.close()
