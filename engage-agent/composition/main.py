"""Entry point for engage-agent."""

from __future__ import annotations

import os

import uvicorn
from dotenv import load_dotenv

from common.logging_setup import configure_logging
from linkedin.creds import load_asrax_creds


def main() -> None:
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    load_dotenv()
    load_asrax_creds()
    configure_logging(force=True)

    host = os.getenv("APP_HOST") or "0.0.0.0"
    port = int(os.getenv("APP_PORT") or "4012")
    uvicorn.run("composition.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
