"""Local API serving command."""

from typing import Annotated

import typer
import uvicorn

app = typer.Typer(help="Serve the MuseGraph recommendation API.", no_args_is_help=True)


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", min=1, max=65535)] = 8000,
    reload: Annotated[bool, typer.Option("--reload")] = False,
) -> None:
    """Run the local FastAPI service."""
    uvicorn.run("musegraph.api.app:app", host=host, port=port, reload=reload)
