from unittest import mock

import pytest
from aiohttp import web
from click.testing import CliRunner

from docstrfmt import rst_extras
from docstrfmt.server import main

test_lengths = [8, 13, 34, 55, 89, 144, 72, None]


@pytest.mark.parametrize("bind_host", ["localhost", "127.0.0.1", None])
@pytest.mark.parametrize("bind_port", [80, 5219, 5555, None])
def test_click(bind_host, bind_port):
    rst_extras.register()
    web.run_app = mock.MagicMock("run_app")
    runner = CliRunner()
    args = []
    if bind_host:
        args += ["--bind-host", bind_host]
    if bind_port:
        args += ["--bind-port", bind_port]
    result = runner.invoke(main, args=args)
    assert result.exit_code == 0
    assert web.run_app.called
    if bind_host:
        assert web.run_app.call_args[1]["host"] == bind_host
    else:
        assert web.run_app.call_args[1]["host"] == "localhost"
    if bind_port:
        assert web.run_app.call_args[1]["port"] == bind_port
    else:
        assert web.run_app.call_args[1]["port"] == 5219


@pytest.mark.parametrize("length", test_lengths)
@pytest.mark.asyncio
async def test_server(client, length):
    rst_extras.register()
    # fill route table
    headers = {
        "X-Line-Length": f"{length}",
    }
    with open("tests/test_files/test_file.rst", "rb") as f:
        data = f.read()
    response = await client.post("/", data=data, headers=headers)
    output = await response.text()
    response = await client.post("/", data=output.encode(), headers=headers)
    output2 = await response.text()
    assert output == output2


@pytest.mark.asyncio
async def test_server_invalid_line_length(client):
    response = await client.post("/", data=b"text\n", headers={"X-Line-Length": "abc"})
    assert response.status == 400
    assert (
        await response.text()
        == "Invalid X-Line-Length header: 'abc' is not an integer."
    )


@pytest.mark.asyncio
async def test_server_invalid_rst(client):
    rst_extras.register()
    with open("tests/test_files/error_files/test_invalid_rst_error.rst", "rb") as f:
        data = f.read()
    response = await client.post("/", data=data)
    assert response.status == 400
    assert await response.text() == (
        'ERROR: File "<server_input>", line 3:\nMalformed table.\nText in column margin'
        " in table line 2."
    )


@pytest.mark.asyncio
async def test_server_invalid_rst_from_formatter(client):
    """Errors raised while formatting (not parsing) are also client errors."""
    rst_extras.register()
    response = await client.post("/", data=b"Title\n=====\n\n:returns:\n")
    assert response.status == 400
    assert await response.text() == (
        'ERROR: File "<server_input>", line 4:\nEmpty `:returns:` field. Please add a'
        " field body or omit completely."
    )


@pytest.mark.asyncio
async def test_server_unexpected_error(client):
    rst_extras.register()
    with mock.patch(
        "docstrfmt.server.Manager.format_node", side_effect=RuntimeError("boom")
    ):
        response = await client.post("/", data=b"text\n")
    assert response.status == 500
    assert await response.text() == "boom"
