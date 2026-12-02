"""Explicit subprocess-capable loop, especially for Windows local development."""

import asyncio
import sys

import uvicorn


def main():
    config = uvicorn.Config("bridge.server:app", host="127.0.0.1", port=8000)
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(server.serve())
        finally:
            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.run_until_complete(loop.shutdown_default_executor())
            asyncio.set_event_loop(None)
            loop.close()
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
