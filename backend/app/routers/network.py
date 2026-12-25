"""Network-graph endpoint derived from recent transactions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Transaction
from ..schemas import GraphEdge, GraphNode, GraphOut, GraphSummary

router = APIRouter(tags=["network"])

FLAG_THRESHOLD = 0.5
# Cap the default view so the SVG stays readable (flagged nodes + neighbours).
_FOCUS_NODE_CAP = 80


def _aggregate(nodes: dict, node_id: str, node_type: str, risk: float, amount: float) -> None:
    """Accumulate a single transaction into a node bucket."""
    node = nodes.get(node_id)
    if node is None:
        nodes[node_id] = {"id": node_id, "type": node_type, "risk": risk, "count": 1, "amount": amount}
        return
    node["risk"] = max(node["risk"], risk)
    node["count"] += 1
    node["amount"] += amount


def _aggregate_edge(edges: dict, source: str, target: str, risk: float, amount: float) -> None:
    """Accumulate a directed edge between two nodes."""
    edge = edges.get((source, target))
    if edge is None:
        edges[(source, target)] = {
            "source": source,
            "target": target,
            "weight": 1,
            "amount": amount,
            "risk": risk,
        }
        return
    edge["weight"] += 1
    edge["amount"] += amount
    edge["risk"] = max(edge["risk"], risk)


@router.get("/network/graph", response_model=GraphOut)
def network_graph(
    limit: int = Query(default=400, ge=1, le=1000),
    focus: str = Query(default="flagged", pattern="^(flagged|all)$"),
    db: Session = Depends(get_db),
) -> GraphOut:
    """Build a upi/merchant/device graph from the most recent transactions.

    ``focus=flagged`` (the default) keeps flagged nodes plus their immediate
    neighbours and caps the node count, so the rendered graph stays readable
    instead of dumping hundreds of unconnected nodes.
    """
    txns = list(
        db.scalars(select(Transaction).order_by(Transaction.ts.desc()).limit(limit)).all()
    )

    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str], dict] = {}

    for txn in txns:
        upi = txn.upi_id
        if not upi:
            continue
        upi_node = f"upi:{upi}"
        _aggregate(nodes, upi_node, "upi", txn.risk_score, txn.amount)

        if txn.merchant:
            merchant_node = f"merchant:{txn.merchant}"
            _aggregate(nodes, merchant_node, "merchant", txn.risk_score, txn.amount)
            _aggregate_edge(edges, upi_node, merchant_node, txn.risk_score, txn.amount)

        if txn.device_id:
            device_node = f"device:{txn.device_id}"
            _aggregate(nodes, device_node, "device", txn.risk_score, txn.amount)
            _aggregate_edge(edges, upi_node, device_node, txn.risk_score, txn.amount)

    if focus == "flagged":
        nodes, edges = _focus_flagged(nodes, edges)

    node_list = [GraphNode(**node) for node in nodes.values()]
    edge_list = [GraphEdge(**edge) for edge in edges.values()]

    summary = GraphSummary(
        nodes=len(node_list),
        edges=len(edge_list),
        flagged_nodes=sum(1 for node in node_list if node.risk >= FLAG_THRESHOLD),
        flagged_edges=sum(1 for edge in edge_list if edge.risk >= FLAG_THRESHOLD),
    )
    return GraphOut(nodes=node_list, edges=edge_list, summary=summary)


def _focus_flagged(
    nodes: dict[str, dict], edges: dict[tuple[str, str], dict]
) -> tuple[dict[str, dict], dict[tuple[str, str], dict]]:
    """Keep flagged nodes + their immediate neighbours, capped for readability."""
    flagged = [nid for nid, node in nodes.items() if node["risk"] >= FLAG_THRESHOLD]
    if not flagged:
        # Nothing flagged in the window: fall back to the highest-risk nodes so
        # the panel is still meaningful rather than empty.
        flagged = [
            nid
            for nid, _ in sorted(nodes.items(), key=lambda kv: kv[1]["risk"], reverse=True)[
                :20
            ]
        ]

    adjacency: dict[str, set[str]] = {}
    for (source, target) in edges:
        adjacency.setdefault(source, set()).add(target)
        adjacency.setdefault(target, set()).add(source)

    keep: set[str] = set(flagged)
    for nid in flagged:
        keep.update(adjacency.get(nid, set()))

    # If the neighbourhood is still crowded, prefer flagged + highest-risk first.
    if len(keep) > _FOCUS_NODE_CAP:
        ordered = sorted(keep, key=lambda nid: (nid not in flagged, -nodes[nid]["risk"]))
        keep = set(ordered[:_FOCUS_NODE_CAP])

    kept_nodes = {nid: node for nid, node in nodes.items() if nid in keep}
    kept_edges = {
        key: edge for key, edge in edges.items() if key[0] in keep and key[1] in keep
    }
    return kept_nodes, kept_edges
