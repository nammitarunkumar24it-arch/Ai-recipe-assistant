"""Development entry point for running the AI Recipe Assistant Flask server."""

from app import create_app
from app.config import Config

config = Config.from_env()
app = create_app(config=config)

if __name__ == "__main__":
    app.run(
        host=config.flask_host,
        port=config.flask_port,
        debug=config.flask_debug,
    )
