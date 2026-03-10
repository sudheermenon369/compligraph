from __future__ import annotations

import logging
from typing import Any, Dict, List, Set, Tuple

from neo4j import Driver

logger = logging.getLogger(__name__)


class GraphExpander:
    """
    Expands from seed nodes by traversing the knowledge graph 1-2 hops
    in both outgoing and incoming directions.
    """

    def __init__(self, driver: Driver, max_nodes: int = 30):
        self.driver = driver
        self.max_nodes = max_nodes

    def expand(
        self,
        seed_nodes: List[Dict[str, Any]],
        hops: int = 2,
    ) -> Dict[str, Any]:
        """
        Returns a subgraph dict:
        {
            "nodes": {uri: node_dict},
            "edges": [{from_uri, rel_type, to_uri}],
            "seed_uris": [...]
        }
        """
        seed_uris = [n["uri"] for n in seed_nodes]
        seed_scores = {n["uri"]: n["score"] for n in seed_nodes}

        all_nodes: Dict[str, Dict[str, Any]] = {}
        all_edges: List[Dict[str, str]] = []
        seen_edges: Set[Tuple[str, str, str]] = set()

        # Initialise with seed nodes
        for n in seed_nodes:
            all_nodes[n["uri"]] = {
                "uri": n["uri"],
                "label": n["label"],
                "types": n["nodeLabels"],
                "properties": n["props"],
                "hop": 0,
                "score": n["score"],
            }

        # Expand hop by hop
        frontier_uris = list(seed_uris)
        for hop in range(1, hops + 1):
            if not frontier_uris:
                break
            if len(all_nodes) >= self.max_nodes:
                break

            outgoing = self._fetch_outgoing(frontier_uris)
            incoming = self._fetch_incoming(frontier_uris)

            next_frontier = []
            for edge, neighbor in outgoing + incoming:
                edge_key = (edge["from_uri"], edge["rel_type"], edge["to_uri"])
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    all_edges.append(edge)

                n_uri = neighbor["uri"]
                if n_uri not in all_nodes:
                    if len(all_nodes) >= self.max_nodes:
                        continue
                    # Score = seed score * decay per hop
                    parent_score = seed_scores.get(
                        edge["from_uri"] if edge["to_uri"] == n_uri else edge["to_uri"],
                        0.5,
                    )
                    neighbor["hop"] = hop
                    neighbor["score"] = parent_score * (0.6 ** hop)
                    all_nodes[n_uri] = neighbor
                    next_frontier.append(n_uri)
                    seed_scores[n_uri] = neighbor["score"]

            frontier_uris = next_frontier

        logger.info(
            "Graph expansion: %d nodes, %d edges (from %d seeds, %d hops)",
            len(all_nodes), len(all_edges), len(seed_uris), hops,
        )

        return {
            "nodes": all_nodes,
            "edges": all_edges,
            "seed_uris": seed_uris,
        }

    def _fetch_outgoing(
        self, uris: List[str]
    ) -> List[Tuple[Dict[str, str], Dict[str, Any]]]:
        """Fetch 1-hop outgoing neighbors for a list of node URIs."""
        cypher = (
            "UNWIND $uris AS uri "
            "MATCH (a {uri: uri})-[r]->(b) "
            "RETURN uri AS from_uri, type(r) AS rel_type, b.uri AS to_uri, "
            "       b.rdfsLabel AS b_label, "
            "       labels(b) AS b_labels, "
            "       properties(b) AS b_props"
        )
        return self._run_neighbor_query(cypher, uris, direction="out")

    def _fetch_incoming(
        self, uris: List[str]
    ) -> List[Tuple[Dict[str, str], Dict[str, Any]]]:
        """Fetch 1-hop incoming neighbors for a list of node URIs."""
        cypher = (
            "UNWIND $uris AS uri "
            "MATCH (b)-[r]->(a {uri: uri}) "
            "RETURN b.uri AS from_uri, type(r) AS rel_type, uri AS to_uri, "
            "       b.rdfsLabel AS b_label, "
            "       labels(b) AS b_labels, "
            "       properties(b) AS b_props"
        )
        return self._run_neighbor_query(cypher, uris, direction="in")

    def _run_neighbor_query(
        self, cypher: str, uris: List[str], direction: str
    ) -> List[Tuple[Dict[str, str], Dict[str, Any]]]:
        results = []
        with self.driver.session() as session:
            records = session.run(cypher, uris=uris)
            for rec in records:
                edge = {
                    "from_uri": rec["from_uri"],
                    "rel_type": rec["rel_type"],
                    "to_uri": rec["to_uri"],
                }
                neighbor_uri = rec["from_uri"] if direction == "in" else rec["to_uri"]
                b_labels = [lbl for lbl in (rec["b_labels"] or [])
                            if lbl != "OWLNamedIndividual"]
                neighbor = {
                    "uri": neighbor_uri,
                    "label": rec["b_label"] or neighbor_uri.rsplit("#", 1)[-1],
                    "types": b_labels,
                    "properties": {
                        k: v for k, v in (rec["b_props"] or {}).items()
                        if k not in ("embedding", "textForEmbedding")
                    },
                }
                results.append((edge, neighbor))
        return results
