from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any, Dict, List

from neo4j import GraphDatabase, Driver

logger = logging.getLogger(__name__)

# Batch size for Neo4j writes
BATCH_SIZE = 50


class Neo4jLoader:
    """
    Loads parsed RDF nodes and relationships into Neo4j.
    APOC-free: groups nodes by label combination and generates
    one Cypher template per distinct label set.
    """

    def __init__(self, driver: Driver):
        self.driver = driver

    def clear_graph(self) -> None:
        """Wipe all nodes and relationships (full replace strategy)."""
        logger.info("Clearing existing graph...")
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
        logger.info("Graph cleared.")

    def drop_indexes(self) -> None:
        """Drop existing vector/text indexes before recreating."""
        with self.driver.session() as session:
            for idx_name in ("node_embedding_index", "node_label_text"):
                try:
                    session.run(f"DROP INDEX {idx_name} IF EXISTS")
                except Exception as e:
                    logger.debug("Could not drop index %s: %s", idx_name, e)
            try:
                session.run(
                    "DROP CONSTRAINT node_uri_unique IF EXISTS"
                )
            except Exception as e:
                logger.debug("Could not drop constraint: %s", e)

    def create_indexes(self) -> None:
        """Create uniqueness constraint, text index, and vector index."""
        logger.info("Creating indexes...")
        with self.driver.session() as session:
            session.run(
                "CREATE CONSTRAINT node_uri_unique IF NOT EXISTS "
                "FOR (n:OWLNamedIndividual) REQUIRE n.uri IS UNIQUE"
            )
            session.run(
                "CREATE TEXT INDEX node_label_text IF NOT EXISTS "
                "FOR (n:OWLNamedIndividual) ON (n.rdfsLabel)"
            )
            session.run(
                "CREATE VECTOR INDEX node_embedding_index IF NOT EXISTS "
                "FOR (n:OWLNamedIndividual) ON (n.embedding) "
                "OPTIONS {indexConfig: {"
                "`vector.dimensions`: 512, "  # voyage-3-lite = 512-dim
                "`vector.similarity_function`: 'cosine'"
                "}}"
            )
        logger.info("Indexes created.")

    def load_nodes(self, nodes: List[Dict[str, Any]]) -> int:
        """
        Load nodes into Neo4j.
        Groups nodes by their label frozenset to avoid APOC dependency.
        Returns total count loaded.
        """
        # Separate individuals from OWL class concept nodes
        individuals = [n for n in nodes if not n.get("is_class_node")]
        class_nodes = [n for n in nodes if n.get("is_class_node")]

        total = 0
        total += self._load_individual_nodes(individuals)
        total += self._load_class_concept_nodes(class_nodes)
        return total

    def _load_individual_nodes(self, nodes: List[Dict[str, Any]]) -> int:
        """Load named individual nodes, grouped by label combination."""
        # Group by frozenset of labels
        groups: Dict[str, List[Dict]] = defaultdict(list)
        for node in nodes:
            labels = node["neo4j_labels"]
            key = "|".join(sorted(labels))
            groups[key].append(node)

        total = 0
        for label_key, group in groups.items():
            labels = label_key.split("|")
            # Build Cypher with explicit labels
            label_str = ":".join(["OWLNamedIndividual"] + labels)
            cypher = (
                f"UNWIND $batch AS row "
                f"MERGE (n:{label_str} {{uri: row.uri}}) "
                f"SET n.localName = row.localName, "
                f"    n.rdfsLabel = row.rdfsLabel, "
                f"    n.rdfsComment = row.rdfsComment, "
                f"    n.textForEmbedding = row.textForEmbedding, "
                f"    n.embedding = row.embedding "
                f"SET n += row.properties "
                f"RETURN count(n) AS cnt"
            )
            batch = [
                {
                    "uri": n["uri"],
                    "localName": n["localName"],
                    "rdfsLabel": n["rdfsLabel"],
                    "rdfsComment": n["rdfsComment"],
                    "textForEmbedding": n["textForEmbedding"],
                    "embedding": n["embedding"],
                    "properties": n["properties"],
                }
                for n in group
            ]
            cnt = self._run_batch(cypher, batch)
            logger.debug("Loaded %d nodes with labels [%s]", cnt, label_key)
            total += cnt

        return total

    def _load_class_concept_nodes(self, nodes: List[Dict[str, Any]]) -> int:
        """Load OWL class concept nodes (searchable via vector but have no rels)."""
        if not nodes:
            return 0
        cypher = (
            "UNWIND $batch AS row "
            "MERGE (n:OWLClass {uri: row.uri}) "
            "SET n.localName = row.localName, "
            "    n.rdfsLabel = row.rdfsLabel, "
            "    n.rdfsComment = row.rdfsComment, "
            "    n.textForEmbedding = row.textForEmbedding, "
            "    n.embedding = row.embedding "
            "RETURN count(n) AS cnt"
        )
        batch = [
            {
                "uri": n["uri"],
                "localName": n["localName"],
                "rdfsLabel": n["rdfsLabel"],
                "rdfsComment": n["rdfsComment"],
                "textForEmbedding": n["textForEmbedding"],
                "embedding": n["embedding"],
            }
            for n in nodes
        ]
        cnt = self._run_batch(cypher, batch)
        logger.debug("Loaded %d OWL class concept nodes", cnt)
        return cnt

    def load_relationships(self, relationships: List[Dict[str, Any]]) -> int:
        """Load directed relationships between nodes."""
        if not relationships:
            return 0

        # Group by relationship type
        by_type: Dict[str, List[Dict]] = defaultdict(list)
        for rel in relationships:
            by_type[rel["rel_type"]].append(rel)

        total = 0
        for rel_type, rels in by_type.items():
            cypher = (
                f"UNWIND $batch AS row "
                f"MATCH (a {{uri: row.from_uri}}) "
                f"MATCH (b {{uri: row.to_uri}}) "
                f"MERGE (a)-[r:{rel_type}]->(b) "
                f"RETURN count(r) AS cnt"
            )
            batch = [{"from_uri": r["from_uri"], "to_uri": r["to_uri"]} for r in rels]
            cnt = self._run_batch(cypher, batch)
            logger.debug("Loaded %d [%s] relationships", cnt, rel_type)
            total += cnt

        return total

    def _run_batch(self, cypher: str, batch: List[Dict]) -> int:
        """Execute a batched Cypher write, returns total count."""
        total = 0
        for i in range(0, len(batch), BATCH_SIZE):
            chunk = batch[i: i + BATCH_SIZE]
            with self.driver.session() as session:
                result = session.run(cypher, batch=chunk)
                record = result.single()
                total += record["cnt"] if record else 0
        return total

    def store_ontology_metadata(self, metadata: dict, system_prompt: str) -> None:
        """
        Upsert an OntologyMetadata node storing the ontology title, description,
        and the Claude-generated system prompt for use at query time.
        """
        with self.driver.session() as session:
            session.run(
                "MERGE (m:OntologyMetadata {id: 'singleton'}) "
                "SET m.title = $title, "
                "    m.description = $description, "
                "    m.version = $version, "
                "    m.creator = $creator, "
                "    m.system_prompt = $system_prompt",
                title=metadata.get("title", ""),
                description=metadata.get("description", ""),
                version=metadata.get("version", ""),
                creator=metadata.get("creator", ""),
                system_prompt=system_prompt,
            )
        logger.info("OntologyMetadata stored (title=%r)", metadata.get("title"))

    def fetch_system_prompt(self) -> str:
        """
        Retrieve the stored system prompt from the OntologyMetadata node.
        Returns empty string if not found (caller should fall back to default).
        """
        with self.driver.session() as session:
            result = session.run(
                "MATCH (m:OntologyMetadata {id: 'singleton'}) "
                "RETURN m.system_prompt AS system_prompt LIMIT 1"
            )
            record = result.single()
            return record["system_prompt"] if record else ""

    def get_node_count(self) -> int:
        with self.driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) AS cnt")
            record = result.single()
            return record["cnt"] if record else 0

    def is_vector_index_ready(self) -> bool:
        """Check if at least one node has an embedding stored."""
        with self.driver.session() as session:
            result = session.run(
                "MATCH (n) WHERE n.embedding IS NOT NULL RETURN count(n) AS cnt LIMIT 1"
            )
            record = result.single()
            return (record["cnt"] if record else 0) > 0
