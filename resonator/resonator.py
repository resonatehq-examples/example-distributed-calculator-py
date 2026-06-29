from __future__ import annotations

import asyncio
import os
import sys
import uuid
from typing import TYPE_CHECKING

from resonate.resonate import Resonate

from resonator import parser

if TYPE_CHECKING:
    from resonate.context import Context


grp = os.getenv("GRP")
pid = os.getenv("PID")


async def add(ctx: Context, x: int, y: int) -> int:
    print(f"{grp}: {x} + {y}")
    return x + y


async def sub(ctx: Context, x: int, y: int) -> int:
    print(f"{grp}: {x} - {y}")
    return x - y


async def mul(ctx: Context, x: int, y: int) -> int:
    print(f"{grp}: {x} * {y}")
    return x * y


async def clc(ctx: Context, expr: parser.Expr) -> int:
    if grp:
        print(f"{grp}/{pid}: {expr}")

    match expr:
        case (op, lhs, rhs):
            # Send the expressions to the exp task queue with
            # preference.
            #
            # The expressions are sent to the task queue as invocations
            # which return a handle so we can wait for the result later.
            px = ctx.options(target="poll://exp/lhs").rpc(clc, lhs)
            py = ctx.options(target="poll://exp/rhs").rpc(clc, rhs)

            # Wait for results from the lhs and rhs tasks.
            vx = await px
            vy = await py

            # Send the operation to the ops task queue.
            #
            # The operation is sent to the task queue as a call which returns
            # the result directly.
            return await ctx.options(target="poll://ops").rpc(op, vx, vy)

        case x:
            return x


def run() -> None:
    asyncio.run(_run())


async def _run() -> None:
    resonate_kwargs: dict = dict(
        url=os.environ.get("RESONATE_URL", "http://localhost:8001"),
    )
    if grp:
        resonate_kwargs["group"] = grp
    if pid:
        resonate_kwargs["pid"] = pid

    r = Resonate(**resonate_kwargs)

    r.register(add, name="+")
    r.register(sub, name="-")
    r.register(mul, name="*")
    r.register(clc, name="=")

    # Worker loop: wait for tasks until interrupted.
    if grp:
        print(f"worker started: group={grp} pid={pid}", flush=True)
        try:
            await asyncio.Event().wait()
        except KeyboardInterrupt:
            pass
        return

    print("""\
RRRR   EEEEE  SSSSS   OOO   N   N  AAAAA  TTTTT  OOO   RRRR
R   R  E      S      O   O  NN  N  A   A    T   O   O  R   R
RRRR   EEEE   SSSSS  O   O  N N N  AAAAA    T   O   O  RRRR
R  R   E          S  O   O  N  NN  A   A    T   O   O  R  R
R   R  EEEEE  SSSSS   OOO   N   N  A   A    T    OOO   R   R

Resonator is a distributed calculator that can calculate basic
arithmetic expressions that contain numbers and the following
symbols:
    ( ) + - *

Resonator splits an expression into tasks (sub expressions) and
distributes those tasks to workers to calculate.

Give it a try by typing an expression such as:
    (1 + 2)
    (1 + 2) * 3
    (1 + 2) * (3 - 4)
""")

    try:
        for line in sys.stdin:
            expr_str = line.rstrip("\n")
            if not expr_str:
                continue
            try:
                handle = r.run(str(uuid.uuid4()), clc, parser.parse(expr_str))
                result = await handle.result()
                print(f"\n{expr_str}\n= {result}\n")
            except Exception as e:
                print(f"Something went wrong: {e}")
    except KeyboardInterrupt:
        pass
    finally:
        await r.stop()


if __name__ == "__main__":
    run()
