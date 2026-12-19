"""Process entry point for the API server."""

import uvicorn

from guiderag.config import get_settings


def run() -> None:
    """Run the API with uvicorn using settings from the environment."""
    settings = get_settings()
    uvicorn.run(
        "guiderag.api.app:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        proxy_headers=True,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    run()
