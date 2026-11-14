"""Demo data CLI.

python -m localmate.demo status
python -m localmate.demo seed [--allow-staging]
python -m localmate.demo cleanup           # dry run: shows what would be removed
python -m localmate.demo cleanup --yes     # deletes demo records only
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from localmate.core.config import get_settings
from localmate.db.session import async_session_factory, engine
from localmate.demo import service
from localmate.demo.seed import DemoSeedError


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m localmate.demo")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Count registered demo records")
    seed = sub.add_parser("seed", help="Insert or update demo records (idempotent)")
    seed.add_argument("--allow-staging", action="store_true")
    clean = sub.add_parser("cleanup", help="Remove demo records (dry run unless --yes)")
    clean.add_argument("--yes", action="store_true", help="Actually delete")
    clean.add_argument(
        "--detach-conversations",
        action="store_true",
        help="Keep users' AI conversations but unlink them from demo destinations",
    )
    args = parser.parse_args(argv)
    settings = get_settings()

    async with async_session_factory() as session:
        try:
            if args.command == "status":
                result = await service.status(session, settings)
            elif args.command == "seed":
                result = await service.seed(session, settings, args.allow_staging)
                await session.commit()
            else:
                result = await service.cleanup(
                    session, execute=args.yes, detach_conversations=args.detach_conversations
                )
                if args.yes:
                    await session.commit()
                else:
                    await session.rollback()
                    result["note"] = "Dry run. Re-run with --yes to delete the deletable rows."
        except DemoSeedError as exc:
            await session.rollback()
            print(f"Refused: {exc}", file=sys.stderr)
            return 2
        except Exception:
            await session.rollback()
            raise
    await engine.dispose()
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
