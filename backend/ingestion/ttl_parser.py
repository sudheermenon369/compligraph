from __future__ import annotations

import logging
import re
from collections import defaultdict, deque
from typing import Any, Dict, List, Set, Tuple

from rdflib import BNode, Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS, OWL, XSD

logger = logging.getLogger(__name__)

# Standard vocabularies — never treated as domain namespaces
_STANDARD_NS = frozenset([
    "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "http://www.w3.org/2000/01/rdf-schema#",
    "http://www.w3.org/2002/07/owl#",
    "http://www.w3.org/2001/XMLSchema#",
    "http://www.w3.org/2004/02/skos/core#",
    "http://purl.org/dc/",
    "http://www.w3.org/ns/",
    "http://xmlns.com/foaf/",
])

# OWL meta-types — subjects typed with these are schema definitions, not instances
OWL_META_TYPES = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.Ontology,
                  OWL.AnnotationProperty, RDFS.Class, RDF.Property}

# Human-readable names for common RDF predicates (used in text synthesis)
PREDICATE_LABELS: Dict[str, str] = {
    "circularId": "Circular ID",
    "circularRefNo": "Reference Number",
    "dateIssued": "Date Issued",
    "validFrom": "Valid From",
    "validUntil": "Valid Until",
    "subject": "Subject",
    "consolidatedUntil": "Consolidated Until",
    "institutionName": "Institution Name",
    "gstn": "GSTN",
    "pan": "PAN",
    "stateCode": "State Code",
    "officeType": "Office Type",
    "jurisdiction": "Jurisdiction",
    "governmentType": "Government Type",
    "auditorType": "Auditor Type",
    "transactionMode": "Transaction Mode",
    "transactionAmount": "Transaction Amount",
    "transactionDate": "Transaction Date",
    "isEligibleForCommission": "Eligible for Commission",
    "ineligibilityReason": "Ineligibility Reason",
    "challanId": "Challan ID",
    "cpin": "CPIN",
    "cin": "CIN",
    "rateValue": "Rate Value",
    "rateUnit": "Rate Unit",
    "rateCurrency": "Currency",
    "claimQuarter": "Claim Quarter",
    "claimAmount": "Claim Amount",
    "submissionDeadlineDays": "Submission Deadline (days)",
    "gstRate": "GST Rate",
    "splitRatio": "Split Ratio",
    "penalRateFormula": "Penal Rate Formula",
    "maxPensionTransactionsPerYear": "Max Pension Transactions Per Year",
}


def _local_name(uri: URIRef) -> str:
    """Extract local fragment from a URI."""
    s = str(uri)
    if "#" in s:
        return s.rsplit("#", 1)[1]
    return s.rsplit("/", 1)[-1]


def _predicate_label(local: str) -> str:
    """Convert camelCase predicate to human-readable label."""
    return PREDICATE_LABELS.get(local, re.sub(r"([A-Z])", r" \1", local).strip().title())


def _in_domain(uri: str, domain_ns: Set[str]) -> bool:
    """Return True if the URI belongs to one of the detected domain namespaces."""
    return any(uri.startswith(ns) for ns in domain_ns)


class TTLParser:
    """
    Parses a Turtle/RDF file and produces:
    - nodes: list of dicts representing named individuals + class-concept nodes
    - relationships: list of dicts representing object property triples

    The domain namespace is auto-detected from the TTL's own prefix declarations,
    so this parser works with any ontology regardless of base URI.
    """

    def parse(self, ttl_path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, str]]:
        g = Graph()
        g.parse(ttl_path, format="turtle")
        logger.info("Parsed TTL graph: %d triples", len(g))

        # Auto-detect domain namespaces from the TTL's prefix bindings
        domain_ns = self._detect_domain_namespaces(g)
        logger.info("Detected domain namespaces: %s", domain_ns)

        # Extract ontology-level metadata (title, description, etc.)
        metadata = self._extract_ontology_metadata(g)

        subclass_map = self._build_subclass_closure(g, domain_ns)
        nodes = []
        relationships = []

        # Collect object properties (predicates in domain namespace that link two URIs)
        obj_props = self._collect_object_properties(g)

        # --- Pass 1: Named Individuals ---
        individuals = self._find_individuals(g, domain_ns)
        logger.info("Found %d named individuals", len(individuals))

        for subj in individuals:
            node = self._build_node(g, subj, subclass_map, domain_ns, is_class=False)
            nodes.append(node)

        # --- Pass 2: OWL Classes as concept nodes (if they have rdfs:comment) ---
        class_nodes = self._build_class_concept_nodes(g, subclass_map, domain_ns, individuals)
        logger.info("Adding %d OWL class concept nodes", len(class_nodes))
        nodes.extend(class_nodes)

        # --- Pass 3: Relationships from object property triples ---
        subj_uris = {n["uri"] for n in nodes}
        for subj, pred, obj in g:
            if isinstance(subj, BNode) or isinstance(obj, BNode):
                continue
            if not isinstance(obj, URIRef):
                continue
            pred_local = _local_name(pred)
            if not _in_domain(str(pred), domain_ns):
                continue
            if pred in (RDF.type, RDFS.subClassOf, RDFS.domain, RDFS.range,
                        OWL.inverseOf):
                continue
            if str(subj) in subj_uris and str(obj) in subj_uris:
                relationships.append({
                    "from_uri": str(subj),
                    "rel_type": self._pred_to_rel_type(pred_local),
                    "to_uri": str(obj),
                })

        logger.info("Built %d nodes, %d relationships", len(nodes), len(relationships))
        return nodes, relationships, metadata

    def _detect_domain_namespaces(self, g: Graph) -> Set[str]:
        """
        Return the set of non-standard namespaces declared in the TTL.
        These are treated as the ontology's own domain namespaces.
        """
        return {
            str(ns)
            for _, ns in g.namespaces()
            if not any(str(ns).startswith(s) for s in _STANDARD_NS)
            and str(ns).strip()
        }

    def _extract_ontology_metadata(self, g: Graph) -> Dict[str, str]:
        """
        Extract metadata from the owl:Ontology node (title, description, version).
        Returns {} if no owl:Ontology triple is present.
        """
        ontology_node = next(g.subjects(RDF.type, OWL.Ontology), None)
        if ontology_node is None:
            logger.warning("No owl:Ontology node found in TTL — metadata will be empty")
            return {}

        def _first(*predicates) -> str:
            for pred in predicates:
                val = next(g.objects(ontology_node, pred), None)
                if val and str(val).strip():
                    return str(val).strip()
            return ""

        metadata = {
            "title": _first(DCTERMS.title, RDFS.label),
            "description": _first(DCTERMS.description, RDFS.comment),
            "version": _first(OWL.versionInfo, DCTERMS.date),
            "creator": _first(DCTERMS.creator),
        }
        logger.info("Ontology metadata extracted: title=%r", metadata.get("title"))
        return {k: v for k, v in metadata.items() if v}

    def _find_individuals(self, g: Graph, domain_ns: Set[str]) -> List[URIRef]:
        """Return all URIRef subjects that are named individuals (not schema defs)."""
        candidates = set()
        for subj in g.subjects():
            if isinstance(subj, BNode):
                continue
            if not _in_domain(str(subj), domain_ns):
                continue
            types = set(g.objects(subj, RDF.type))
            if not types:
                continue
            # Skip if any type marks it as a schema construct
            if types & OWL_META_TYPES:
                continue
            # Must have at least one domain type
            domain_types = {t for t in types if _in_domain(str(t), domain_ns)}
            if domain_types:
                candidates.add(subj)
        return list(candidates)

    def _build_subclass_closure(self, g: Graph, domain_ns: Set[str]) -> Dict[str, Set[str]]:
        """
        Returns a map from class URI → set of all ancestor class local names
        (including itself), computed via BFS on rdfs:subClassOf.
        """
        parents: Dict[str, List[str]] = defaultdict(list)
        for s, _, o in g.triples((None, RDFS.subClassOf, None)):
            if isinstance(s, URIRef) and isinstance(o, URIRef):
                parents[str(s)].append(str(o))

        closure: Dict[str, Set[str]] = {}
        all_classes = set(parents.keys()) | {p for ps in parents.values() for p in ps}

        for cls in all_classes:
            visited: Set[str] = set()
            queue = deque([cls])
            while queue:
                current = queue.popleft()
                if current in visited:
                    continue
                visited.add(current)
                for parent in parents.get(current, []):
                    queue.append(parent)
            closure[cls] = {_local_name(URIRef(u)) for u in visited
                            if _in_domain(u, domain_ns)}

        return closure

    def _build_node(self, g: Graph, subj: URIRef, subclass_map: Dict,
                    domain_ns: Set[str], is_class: bool = False) -> Dict[str, Any]:
        uri = str(subj)
        local = _local_name(subj)

        # Collect labels from rdf:type and subclass hierarchy
        types = [t for t in g.objects(subj, RDF.type) if isinstance(t, URIRef)]
        domain_types = [_local_name(t) for t in types if _in_domain(str(t), domain_ns)]

        # Expand via subclass closure
        all_labels: Set[str] = set(domain_types)
        for t_uri in types:
            t_str = str(t_uri)
            if t_str in subclass_map:
                all_labels.update(subclass_map[t_str])

        # Core labels to use as Neo4j labels (filter out OWL builtins)
        neo4j_labels = sorted([lbl for lbl in all_labels
                                if lbl not in {"NamedIndividual", "Thing"}])
        if is_class:
            neo4j_labels = [local, "OWLClass"]

        rdfs_label = str(next(g.objects(subj, RDFS.label), local))
        rdfs_comment = str(next(g.objects(subj, RDFS.comment), ""))

        # Collect all datatype properties
        props: Dict[str, Any] = {}
        for pred, obj in g.predicate_objects(subj):
            if not isinstance(obj, Literal):
                continue
            pred_local = _local_name(pred)
            if pred_local in ("label", "comment", "seeAlso", "isDefinedBy"):
                continue
            value = self._coerce_literal(obj)
            props[pred_local] = value

        text = self._synthesize_text(local, rdfs_label, rdfs_comment, neo4j_labels, props)

        return {
            "uri": uri,
            "localName": local,
            "rdfsLabel": rdfs_label,
            "rdfsComment": rdfs_comment,
            "neo4j_labels": neo4j_labels,
            "is_class_node": is_class,
            "properties": props,
            "textForEmbedding": text,
            "embedding": None,  # filled by embedder
        }

    def _build_class_concept_nodes(self, g: Graph, subclass_map: Dict,
                                   domain_ns: Set[str],
                                   individual_subjects: List[URIRef]) -> List[Dict[str, Any]]:
        """
        Build searchable concept nodes from OWL class definitions that have
        rdfs:comment but no named individuals (e.g. EligibilityRule, CommissionClaim).
        """
        individual_uris = {str(s) for s in individual_subjects}
        concept_nodes = []

        for subj, _, _ in g.triples((None, RDF.type, OWL.Class)):
            if isinstance(subj, BNode):
                continue
            if not _in_domain(str(subj), domain_ns):
                continue
            if str(subj) in individual_uris:
                continue
            comment_val = next(g.objects(subj, RDFS.comment), None)
            if not comment_val:
                continue  # only create concept nodes if there's substantive text
            node = self._build_node(g, subj, subclass_map, domain_ns, is_class=True)
            concept_nodes.append(node)

        return concept_nodes

    def _synthesize_text(self, local: str, label: str, comment: str,
                         types: List[str], props: Dict[str, Any]) -> str:
        """Build a rich text chunk for vector embedding."""
        parts = []
        type_str = " and ".join(t for t in types if t not in ("OWLClass",)) or local
        parts.append(f"{label} is a {type_str}.")
        if comment:
            parts.append(comment)
        for key, val in props.items():
            human_key = _predicate_label(key)
            parts.append(f"{human_key}: {val}.")
        return " ".join(parts)

    def _coerce_literal(self, lit: Literal) -> Any:
        """Convert rdflib Literal to a Python native type."""
        dt = str(lit.datatype) if lit.datatype else ""
        if "integer" in dt or "int" in dt:
            try:
                return int(lit)
            except (ValueError, TypeError):
                pass
        if "decimal" in dt or "float" in dt or "double" in dt:
            try:
                return float(lit)
            except (ValueError, TypeError):
                pass
        if "boolean" in dt:
            return str(lit).lower() == "true"
        return str(lit)

    def _collect_object_properties(self, g: Graph) -> Set[str]:
        """Return set of local names for all owl:ObjectProperty subjects."""
        return {
            _local_name(s)
            for s, _, _ in g.triples((None, RDF.type, OWL.ObjectProperty))
            if isinstance(s, URIRef)
        }

    @staticmethod
    def _pred_to_rel_type(local: str) -> str:
        """Convert camelCase predicate local name to SCREAMING_SNAKE_CASE."""
        s = re.sub(r"([A-Z])", r"_\1", local).upper()
        return s.lstrip("_")
