"""Cent-based, deterministic settlement of two members' personal advances."""
from collections import defaultdict, deque
from decimal import Decimal, ROUND_HALF_UP


def cents(value):
    return int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def snapshot(purchases, refunds, payments, through, first):
    """Match opposite open positions FIFO at month end, including unapplied cash.

    Order by budget month, booking date and ID, with purchases before cash on the
    same date. A later purchase cannot displace cash from an already settled claim.
    Merchant refunds adjust the original split from the month the credit was booked.
    """
    reductions = defaultdict(int)
    for credit in refunds:
        if credit["period"] <= through:
            reductions[credit["purchase"]] += credit["cents"]

    advances = [0, 0]
    shares = [0, 0]
    entries = []
    events = []
    for p in sorted(purchases, key=lambda p: (p["period"], p["date"], p["id"])):
        if p["period"] > through:
            continue
        net = max(0, p["gross"] - reductions[p["key"]])
        # Apply an original merchant refund across booked instalments, once and in order.
        financed = p.get("financed_purchase")
        if financed and reductions[financed]:
            applied = min(net, reductions[financed])
            net -= applied
            reductions[financed] -= applied
        share1 = (net * p["percent"] + 50) // 100
        portions = (share1, net - share1)
        side = 0 if p["payer"] == first else 1
        advances[side] += net
        shares[0] += portions[0]
        shares[1] += portions[1]
        claim = portions[1 - side]
        entry = dict(p, kind="purchase", net=net, claim=claim, offset=0, paid=0, remaining=claim, side=side)
        events.append(entry)

    balance = advances[0] - shares[0]
    for payment in payments:
        if payment["period"] > through or payment["voided"]:
            continue
        side = 0 if payment["debtor"] == first else 1
        balance += payment["cents"] * (1 if side == 0 else -1)
        events.append(dict(payment, kind="payment", remaining=payment["cents"], side=side))

    claims = [deque(), deque()]
    allocations = defaultdict(list)
    for entry in sorted(events, key=lambda x: (x["period"], x["date"], x["kind"] == "payment", x["id"])):
        if entry["kind"] == "purchase":
            entries.append(entry)
        opposite = claims[1 - entry["side"]]
        while entry["remaining"] and opposite:
            other = opposite[0]
            used = min(entry["remaining"], other["remaining"])
            for source, target in ((entry, other), (other, entry)):
                if source["kind"] == "purchase":
                    source["offset" if target["kind"] == "purchase" else "paid"] += used
                elif target["kind"] == "purchase":
                    allocations[source["id"]].append({"purchase": target["key"], "cents": used})
            entry["remaining"] -= used
            other["remaining"] -= used
            if not other["remaining"]:
                opposite.popleft()
        if entry["remaining"]:
            claims[entry["side"]].append(entry)
    for p in entries:
        p["state"] = ("settled" if not p["remaining"] else
                      "partial" if p["remaining"] < p["claim"] else "due")
    return dict(advances=advances, shares=shares, balance=balance, purchases=entries,
                allocations=dict(allocations))
