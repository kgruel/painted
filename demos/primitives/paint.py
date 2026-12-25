#!/usr/bin/env python3
"""paint() — the single entry point.

paint(subject) shows any value by what it says it is: a scalar as itself,
a dict as its fields, a list as its items, several records of one class as a
table. A list of numbers is not a chart until you say so: paint(Chart(x)).

This is the top of the ladder — the recurring verb the whole stack renders
through. Everything below it (Block, compose, print_block) is done for you.

Run: uv run demos/primitives/paint.py
"""

from dataclasses import dataclass

from painted import Chart, paint


def demo_scalars() -> None:
    paint("deploy complete")
    paint(42)
    paint(True)
    paint()


def demo_dict() -> None:
    paint({"host": "prod-1", "status": "healthy", "uptime": "14d 3h", "cpu": 0.45})
    paint()


def demo_list() -> None:
    paint(["api", "worker", "scheduler", "cache"])
    paint()


def demo_nested() -> None:
    # Each level is its fields: a nested dict is not a tree until you say so.
    paint(
        {
            "cluster": {
                "prod-1": {"status": "healthy", "cpu": 0.45},
                "prod-2": {"status": "degraded", "cpu": 0.91},
            },
            "version": "2.4.1",
        }
    )
    paint()


def demo_declared() -> None:
    # A dataclass says what its fields are.
    @dataclass
    class Server:
        name: str
        port: int
        healthy: bool

    paint(Server("api", 8080, True))
    paint()


def demo_items_and_chart() -> None:
    # A list of numbers is items. Paint a picture of it to choose another arrangement.
    series = [3, 7, 2, 9, 5, 8, 1, 6, 4, 10, 3, 7]
    paint(series[:4])
    paint()
    paint(Chart(series))


def demo() -> None:
    demo_scalars()
    demo_dict()
    demo_list()
    demo_nested()
    demo_declared()
    demo_items_and_chart()


if __name__ == "__main__":
    demo()
