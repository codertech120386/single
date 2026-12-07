"""python -m taskboard: serve the API on $PORT (default 8080), data in $TASKBOARD_DB (default in memory)."""

import os

from .api import serve
from .service import TaskService
from .store import Store


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    srv = serve(TaskService(Store(os.environ.get("TASKBOARD_DB", ":memory:"))), port=port)
    print(f"taskboard listening on :{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
