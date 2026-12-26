"""Record an order lookup with the demo model. No API key required.

    PYTHONPATH=src python examples/order_agent.py
"""

from pathlib import Path

from runproof import Run
from runproof.demo import demo_transport


def lookup_order(order_id: str) -> dict:
    return {"order_id": order_id, "total": "42.00"}


def main() -> None:
    out = Path("runs/order-agent.runproof.json")
    with Run(
        kind="agent",
        name="order-agent",
        capture_content=True,
        claims_path="runs/claims.sqlite",
    ) as run:
        run.chat(
            provider="demo",
            model="demo-small",
            messages=[{"role": "user", "content": "Look up order A-19."}],
            transport=demo_transport,
            cost={"currency": "USD", "amount": 0, "source": "price_table"},
        )
        result = run.tool(
            "lookup_order",
            {"order_id": "A-19"},
            lookup_order,
            side_effect=False,
        )
        print(result)
        run.write(out)
    print(out)


if __name__ == "__main__":
    main()
