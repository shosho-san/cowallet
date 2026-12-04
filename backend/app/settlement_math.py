"""Cent-based, deterministic settlement of two members' personal advances."""
from collections import defaultdict, deque
from decimal import Decimal, ROUND_HALF_UP


def cents(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def snapshot(purchases, refunds, payments, through, first):
    """As of a month end. Opposite claims cancel oldest first, then cash is applied FIFO.

    An excess cash payment stays in the balance, even if a purchase is subsequently
    removed or refunded. A merchant credit changes the net split from its booking month.
    """
    reductions = defaultdict(int)
    for credit in refunds:
        if credit["period"] <= through:
            reductions[credit["purchase"]] += credit["cents"]

    advances = [0, 0]
    shares = [0, 0]
    entries = []
    claims = [deque(), deque()]
    allocations = defaultdict(list)

    def apply(entry, side, amount):
        opposite = claims[1 - side]
        while amount and opposite:
            other = opposite[0]
            used = min(amount, other["remaining"])
            for source, target in ((entry, other), (other, entry)):
                if source["kind"] == "payment" and target["kind"] == "purchase":
                    allocations[source["id"]].append({"purchase": target["key"], "cents": used})
                if source["kind"] == "purchase":
                    source["offset" if target["kind"] == "purchase" else "paid"] += used
            amount -= used
            other["remaining"] -= used
            if not other["remaining"]:
                opposite.popleft()
        entry["remaining"] = amount
        if amount:
            claims[side].append(entry)

    for p in sorted(purchases, key=lambda x: (x["period"], x["date"], x["id"])):
        if p["period"] > through:
            continue
        net = max(0, p["gross"] - reductions[p["key"]])
        share1 = (net * p["percent"] + 50) // 100
        portions = (share1, net - share1)
        side = 0 if p["payer"] == first else 1
        advances[side] += net
        shares[0] += portions[0]
        shares[1] += portions[1]
        entry = dict(p, kind="purchase", net=net, claim=portions[1-side], offset=0, paid=0)
        entries.append(entry)
        apply(entry, side, entry["claim"])

    balance = advances[0] - shares[0]
    for payment in sorted(payments, key=lambda x: (x["date"], x["id"])):
        if payment["period"] > through or payment["voided"]:
            continue
        side = 0 if payment["debtor"] == first else 1
        balance += payment["cents"] * (1 if side == 0 else -1)
        apply(dict(payment, kind="payment"), side, payment["cents"])
    for p in entries:
        p["state"] = ("settled" if not p["remaining"] else
                      "partial" if p["remaining"] < p["claim"] else "due")
    return dict(advances=advances, shares=shares, balance=balance, purchases=entries,
                allocations=dict(allocations))
