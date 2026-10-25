"""A local, Zep-compatible graph client backed by Graphiti (Neo4j) and an OpenAI-compatible LLM.

Selected with GRAPH_BACKEND=graphiti. It implements the subset of the zep-cloud
client that MiroFish calls (graph create/get/delete/set_ontology/add/search,
node and edge reads and paging, episode status, and the Batch API) so the
existing services run unchanged. Everything stays on this machine: the graph
lives in a local Neo4j and extraction/embeddings use the configured endpoint
(for example Ollama).

Graphiti is async; one background event loop owns the Graphiti instance and a
single worker processes episodes in order, as Graphiti recommends.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import uuid
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

from pydantic import BaseModel, Field, create_model

from .logger import get_logger

logger = get_logger("mirofish.graphiti")

os.environ.setdefault("GRAPHITI_TELEMETRY_ENABLED", "false")
# Graphiti re-runs CREATE INDEX on start; Neo4j reports each existing index as an error.
import logging  # noqa: E402

for _name in ("neo4j", "neo4j.notifications", "graphiti_core.driver.neo4j_driver"):
    logging.getLogger(_name).setLevel(logging.CRITICAL)

# Graphiti's EntityNode/EntityEdge own these names; custom attributes must not reuse them.
_PROTECTED = {
    "uuid", "name", "group_id", "labels", "created_at", "name_embedding", "summary",
    "attributes", "fact", "fact_embedding", "episodes", "expired_at", "valid_at",
    "invalid_at", "source_node_uuid", "target_node_uuid",
}
_EPISODE_ATTEMPTS = 2


def _env(name: str, *fallbacks: str, default: str | None = None) -> str | None:
    for key in (name, *fallbacks):
        value = os.environ.get(key)
        if value:
            return value
    return default


def _not_found(message: str) -> Exception:
    try:
        from zep_cloud import NotFoundError

        return NotFoundError(body={"message": message})
    except Exception:  # pragma: no cover - zep_cloud is a project dependency
        return LookupError(message)


def _iso(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _node(node: Any) -> SimpleNamespace:
    return SimpleNamespace(
        uuid_=node.uuid, uuid=node.uuid, name=node.name, labels=list(node.labels or []),
        summary=getattr(node, "summary", "") or "", attributes=dict(getattr(node, "attributes", {}) or {}),
        created_at=_iso(getattr(node, "created_at", None)),
    )


_RELATION_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_ .:-]{0,79}$")


def _relation_name(name: Any) -> str:
    """Relation names are short labels. A small local model sometimes writes a sentence,
    or text in another language, into the name; show those as RELATES_TO."""
    return name if isinstance(name, str) and _RELATION_NAME.match(name) else "RELATES_TO"


def _edge(edge: Any) -> SimpleNamespace:
    name = _relation_name(edge.name)
    return SimpleNamespace(
        uuid_=edge.uuid, uuid=edge.uuid, name=name, fact=edge.fact, fact_type=name,
        source_node_uuid=edge.source_node_uuid, target_node_uuid=edge.target_node_uuid,
        attributes=dict(getattr(edge, "attributes", {}) or {}),
        created_at=_iso(getattr(edge, "created_at", None)), valid_at=_iso(getattr(edge, "valid_at", None)),
        invalid_at=_iso(getattr(edge, "invalid_at", None)), expired_at=_iso(getattr(edge, "expired_at", None)),
        episodes=list(getattr(edge, "episodes", []) or []),
    )


def _parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- ontology

def _fields_of(model_cls: Any) -> dict[str, str]:
    fields = getattr(model_cls, "model_fields", None) or {}
    return {name: (info.description or name.replace("_", " ")) for name, info in fields.items()}


def _describe(model_cls: Any, fallback: str) -> str:
    return (getattr(model_cls, "__doc__", None) or fallback).strip()


def _make_model(name: str, description: str, fields: dict[str, str]) -> type[BaseModel]:
    definitions = {}
    for field_name, field_description in fields.items():
        safe = field_name if field_name.lower() not in _PROTECTED else f"entity_{field_name}"
        definitions[safe] = (Optional[str], Field(default=None, description=field_description))
    model = create_model(name, __base__=BaseModel, **definitions)
    model.__doc__ = description
    return model


def ontology_from_zep(entities: dict | None, edges: dict | None) -> dict:
    """Serializable form of the zep-cloud ontology classes MiroFish builds."""
    result = {"entities": {}, "edges": {}}
    for name, model_cls in (entities or {}).items():
        result["entities"][name] = {"description": _describe(model_cls, f"A {name} entity."),
                                    "fields": _fields_of(model_cls)}
    for name, value in (edges or {}).items():
        model_cls, source_targets = value
        pairs = [[getattr(st, "source", None) or "Entity", getattr(st, "target", None) or "Entity"]
                 for st in source_targets or []]
        result["edges"][name] = {"description": _describe(model_cls, f"A {name} relationship."),
                                 "fields": _fields_of(model_cls), "source_targets": pairs or [["Entity", "Entity"]]}
    return result


def graphiti_types(ontology: dict | None) -> dict:
    """entity_types, edge_types and edge_type_map for Graphiti.add_episode."""
    if not ontology:
        return {}
    entity_types = {name: _make_model(name, spec["description"], spec["fields"])
                    for name, spec in ontology.get("entities", {}).items()}
    edge_types, edge_type_map = {}, {}
    for name, spec in ontology.get("edges", {}).items():
        edge_types[name] = _make_model(name, spec["description"], spec["fields"])
        for source, target in spec.get("source_targets", []):
            edge_type_map.setdefault((source, target), []).append(name)
    kwargs = {}
    if entity_types:
        kwargs["entity_types"] = entity_types
    if edge_types:
        kwargs["edge_types"] = edge_types
        kwargs["edge_type_map"] = edge_type_map
    return kwargs


# ---------------------------------------------------------------- local state

class _Registry:
    """Graph metadata and ontologies, persisted next to the simulations."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.data = {"graphs": {}}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                logger.warning("Graphiti registry unreadable; starting empty")

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, self.path)

    def graph(self, graph_id: str) -> dict | None:
        return self.data["graphs"].get(graph_id)


@dataclass
class _Item:
    sequence_index: int
    graph_id: str
    data: str
    source_description: str
    metadata: dict
    episode_uuid: str
    status: str = "pending"
    error: str | None = None
    graphiti_uuid: str | None = None
    entities: list = field(default_factory=list)  # names Graphiti extracted from this chunk


@dataclass
class _Batch:
    batch_id: str
    metadata: dict
    status: str = "draft"
    items: list[_Item] = field(default_factory=list)


# ---------------------------------------------------------------- the client

class GraphitiZepClient:
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="graphiti-loop", daemon=True)
        self._thread.start()
        data_dir = Path(_env("GRAPHITI_DATA_DIR", default=str(
            Path(__file__).resolve().parents[2] / "uploads" / "graphiti")))
        self.registry = _Registry(data_dir / "registry.json")
        self.batches: dict[str, _Batch] = {}
        self.episodes: dict[str, str] = {}  # episode uuid -> pending | processing | succeeded | failed
        self.graphiti = self._run(self._create(), timeout=120)
        self._queue: asyncio.Queue = self._run(self._make_queue())
        asyncio.run_coroutine_threadsafe(self._worker(), self._loop)
        self.graph = _GraphApi(self)
        self.batch = _BatchApi(self)

    # -- event loop plumbing
    def _run(self, coroutine, timeout: float | None = 300):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout)

    async def _make_queue(self):
        return asyncio.Queue()

    async def _create(self):
        warnings.filterwarnings("ignore", category=DeprecationWarning, module="graphiti_core")
        from graphiti_core import Graphiti
        from graphiti_core.cross_encoder.openai_reranker_client import OpenAIRerankerClient
        from graphiti_core.driver.neo4j_driver import Neo4jDriver
        from graphiti_core.embedder.openai import OpenAIEmbedder, OpenAIEmbedderConfig
        from graphiti_core.llm_client.config import LLMConfig
        from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient

        base_url = _env("GRAPHITI_LLM_BASE_URL", "LLM_BASE_URL", default="http://127.0.0.1:11434/v1")
        api_key = _env("GRAPHITI_LLM_API_KEY", "LLM_API_KEY", default="local")
        model = _env("GRAPHITI_LLM_MODEL", "LLM_MODEL_NAME", default="qwen2.5:7b")
        llm_config = LLMConfig(api_key=api_key, model=model, small_model=model, base_url=base_url)
        llm = OpenAIGenericClient(config=llm_config)
        embedder = OpenAIEmbedder(OpenAIEmbedderConfig(
            api_key=_env("GRAPHITI_EMBEDDING_API_KEY", default=api_key),
            embedding_model=_env("GRAPHITI_EMBEDDING_MODEL", default="nomic-embed-text"),
            embedding_dim=int(_env("GRAPHITI_EMBEDDING_DIM", default="768")),
            base_url=_env("GRAPHITI_EMBEDDING_BASE_URL", default=base_url),
        ))
        driver = Neo4jDriver(
            uri=_env("GRAPHITI_NEO4J_URI", default="bolt://127.0.0.1:7687"),
            user=_env("GRAPHITI_NEO4J_USER", default="neo4j"),
            password=_env("GRAPHITI_NEO4J_PASSWORD", default="mirofish-local"),
        )
        graphiti = Graphiti(graph_driver=driver, llm_client=llm, embedder=embedder,
                            cross_encoder=OpenAIRerankerClient(client=llm, config=llm_config))
        await graphiti.build_indices_and_constraints()
        logger.info("Graphiti ready: model=%s neo4j=%s", model, driver.client)
        return graphiti

    # -- episode processing (one at a time, in order)
    def enqueue(self, item: _Item, batch: _Batch | None = None):
        self.episodes[item.episode_uuid] = "pending"
        self._loop.call_soon_threadsafe(self._queue.put_nowait, (item, batch))

    async def _worker(self):
        while True:
            item, batch = await self._queue.get()
            item.status = "processing"
            self.episodes[item.episode_uuid] = "processing"
            graph = self.registry.graph(item.graph_id) or {}
            types = graphiti_types(graph.get("ontology"))
            for attempt in range(1, _EPISODE_ATTEMPTS + 1):
                try:
                    from graphiti_core.nodes import EpisodeType

                    # Graphiti's uuid= argument means "update an existing episode", so let it
                    # create one and keep MiroFish's id as the public handle.
                    result = await self.graphiti.add_episode(
                        name=f"{item.graph_id}-{item.sequence_index}",
                        episode_body=item.data,
                        source=EpisodeType.text,
                        source_description=item.source_description or "MiroFish",
                        reference_time=_parse_time(item.metadata.get("created_at")),
                        group_id=item.graph_id,
                        custom_extraction_instructions=_env(
                            "GRAPHITI_EXTRACTION_INSTRUCTIONS",
                            default="Write every entity name, summary and fact in English, "
                                    "even if the source or your own default language differs."),
                        **types,
                    )
                    item.graphiti_uuid = result.episode.uuid
                    item.entities = [n.name for n in (getattr(result, "nodes", None) or []) if getattr(n, "name", None)][:8]
                    item.status, item.error = "succeeded", None
                    break
                except Exception as error:  # extraction errors from small local models
                    item.status, item.error = "failed", f"{type(error).__name__}: {error}"[:500]
                    logger.warning("Graphiti episode %s attempt %s failed: %s",
                                   item.episode_uuid, attempt, item.error)
            self.episodes[item.episode_uuid] = item.status
            if batch is not None:
                self._settle(batch)
            self._queue.task_done()

    @staticmethod
    def _settle(batch: _Batch):
        statuses = {item.status for item in batch.items}
        if statuses & {"pending", "processing"}:
            batch.status = "processing"
        elif statuses == {"succeeded"}:
            batch.status = "succeeded"
        elif "succeeded" in statuses:
            batch.status = "partial"
        else:
            batch.status = "failed"


class _WithRaw:
    def __init__(self, fetch):
        self._fetch = fetch

    def get_by_graph_id(self, graph_id: str, limit: int = 100, cursor: str | None = None, **_):
        items = self._fetch(graph_id, limit, cursor)
        headers = {"zep-next-cursor": items[-1].uuid_} if len(items) >= limit and items else {}
        return SimpleNamespace(data=items, headers=headers)


class _NodeApi:
    def __init__(self, client: GraphitiZepClient):
        self.client = client
        self.with_raw_response = _WithRaw(self._page)

    def _page(self, graph_id, limit, cursor):
        from graphiti_core.nodes import EntityNode

        nodes = self.client._run(EntityNode.get_by_group_ids(
            self.client.graphiti.driver, [graph_id], limit=limit, uuid_cursor=cursor))
        return [_node(n) for n in nodes]

    def get_by_graph_id(self, graph_id: str, limit: int = 100, cursor: str | None = None, **_):
        return self._page(graph_id, limit, cursor)

    def get(self, uuid_: str):
        from graphiti_core.nodes import EntityNode

        try:
            return _node(self.client._run(EntityNode.get_by_uuid(self.client.graphiti.driver, uuid_)))
        except Exception as error:
            raise _not_found(f"node {uuid_} not found") from error

    def get_edges(self, node_uuid: str):
        from graphiti_core.edges import EntityEdge

        edges = self.client._run(EntityEdge.get_by_node_uuid(self.client.graphiti.driver, node_uuid))
        return [_edge(e) for e in edges]


class _EdgeApi:
    def __init__(self, client: GraphitiZepClient):
        self.client = client
        self.with_raw_response = _WithRaw(self._page)

    def _page(self, graph_id, limit, cursor):
        from graphiti_core.edges import EntityEdge

        try:
            edges = self.client._run(EntityEdge.get_by_group_ids(
                self.client.graphiti.driver, [graph_id], limit=limit, uuid_cursor=cursor))
        except Exception as error:
            # Graphiti raises when a group has no edges yet.
            if "not found" in str(error).lower():
                return []
            raise
        return [_edge(e) for e in edges]

    def get_by_graph_id(self, graph_id: str, limit: int = 100, cursor: str | None = None, **_):
        return self._page(graph_id, limit, cursor)


class _EpisodeApi:
    def __init__(self, client: GraphitiZepClient):
        self.client = client

    def get(self, uuid_: str):
        status = self.client.episodes.get(uuid_)
        if status is None:
            from graphiti_core.nodes import EpisodicNode

            try:
                self.client._run(EpisodicNode.get_by_uuid(self.client.graphiti.driver, uuid_))
                status = "succeeded"
            except Exception as error:
                raise _not_found(f"episode {uuid_} not found") from error
        return SimpleNamespace(uuid_=uuid_, processed=status in {"succeeded", "failed"}, status=status)


class _GraphApi:
    def __init__(self, client: GraphitiZepClient):
        self.client = client
        self.node = _NodeApi(client)
        self.edge = _EdgeApi(client)
        self.episode = _EpisodeApi(client)

    def create(self, graph_id: str, name: str | None = None, description: str | None = None, **_):
        registry = self.client.registry
        with registry.lock:
            registry.data["graphs"][graph_id] = {
                "graph_id": graph_id, "name": name, "description": description,
                "created_at": datetime.now(timezone.utc).isoformat(), "ontology": None,
            }
            registry.save()
        return SimpleNamespace(graph_id=graph_id, name=name, description=description)

    def get(self, graph_id: str):
        graph = self.client.registry.graph(graph_id)
        if not graph:
            raise _not_found(f"graph {graph_id} not found")
        return SimpleNamespace(**{k: v for k, v in graph.items() if k != "ontology"})

    def set_ontology(self, graph_ids: list[str] | None = None, entities: dict | None = None,
                     edges: dict | None = None, **_):
        ontology = ontology_from_zep(entities, edges)
        registry = self.client.registry
        with registry.lock:
            for graph_id in graph_ids or []:
                registry.data["graphs"].setdefault(graph_id, {"graph_id": graph_id})["ontology"] = ontology
            registry.save()

    def add(self, graph_id: str, data: str, type: str = "text", created_at: str | None = None,
            source_description: str | None = None, metadata: dict | None = None, **_):
        item = _Item(sequence_index=0, graph_id=graph_id, data=data,
                     source_description=source_description or "MiroFish",
                     metadata=dict(metadata or {}, created_at=created_at), episode_uuid=str(uuid.uuid4()))
        self.client.enqueue(item)
        return SimpleNamespace(uuid_=item.episode_uuid, uuid=item.episode_uuid, processed=False)

    def search(self, graph_id: str, query: str, limit: int = 10, scope: str = "edges", **_):
        from graphiti_core.search.search_config_recipes import EDGE_HYBRID_SEARCH_RRF, NODE_HYBRID_SEARCH_RRF

        config = (NODE_HYBRID_SEARCH_RRF if scope == "nodes" else EDGE_HYBRID_SEARCH_RRF).model_copy(deep=True)
        config.limit = int(limit)
        results = self.client._run(self.client.graphiti.search_(query, config=config, group_ids=[graph_id]))
        return SimpleNamespace(edges=[_edge(e) for e in results.edges or []],
                               nodes=[_node(n) for n in results.nodes or []])

    def delete(self, graph_id: str, **_):
        from graphiti_core.nodes import Node

        self.client._run(Node.delete_by_group_id(self.client.graphiti.driver, graph_id))
        registry = self.client.registry
        with registry.lock:
            registry.data["graphs"].pop(graph_id, None)
            registry.save()


class _BatchApi:
    def __init__(self, client: GraphitiZepClient):
        self.client = client

    def create(self, metadata: dict | None = None, **_):
        batch = _Batch(batch_id=str(uuid.uuid4()), metadata=dict(metadata or {}))
        self.client.batches[batch.batch_id] = batch
        return self._summary(batch)

    def add(self, batch_id: str, items: list, **_):
        batch = self._batch(batch_id)
        added = []
        for raw in items:
            item = _Item(sequence_index=len(batch.items), graph_id=getattr(raw, "graph_id", None),
                         data=getattr(raw, "data", ""), source_description=getattr(raw, "source_description", ""),
                         metadata=dict(getattr(raw, "metadata", None) or {}), episode_uuid=str(uuid.uuid4()))
            batch.items.append(item)
            added.append(self._item(item))
        return added

    def process(self, batch_id: str, **_):
        batch = self._batch(batch_id)
        batch.status = "processing"
        for item in batch.items:
            self.client.enqueue(item, batch)
        return self._summary(batch)

    def get(self, batch_id: str, **_):
        return self._summary(self._batch(batch_id))

    def list(self, limit: int = 100, cursor: Any = None, **_):
        return SimpleNamespace(batches=[self._summary(b) for b in self.client.batches.values()], next_cursor=None)

    def list_items(self, batch_id: str, limit: int = 100, cursor: Any = None, **_):
        return SimpleNamespace(items=[self._item(i) for i in self._batch(batch_id).items], next_cursor=None)

    def _batch(self, batch_id: str) -> _Batch:
        batch = self.client.batches.get(batch_id)
        if batch is None:
            raise _not_found(f"batch {batch_id} not found")
        return batch

    @staticmethod
    def _item(item: _Item):
        return SimpleNamespace(sequence_index=item.sequence_index, episode_uuid=item.episode_uuid,
                               source_uuid=item.episode_uuid, status=item.status, error=item.error)

    @staticmethod
    def _summary(batch: _Batch):
        done = sum(1 for i in batch.items if i.status == "succeeded")
        total = len(batch.items) or 1
        working = next((i for i in batch.items if i.status == "processing"), None)
        finished = [i for i in batch.items if i.status == "succeeded" and i.entities]
        current = None
        if working is not None or finished:
            current = {"index": working.sequence_index + 1 if working else None, "total": len(batch.items),
                       "preview": " ".join((working.data if working else "").split())[:140],
                       "entities": finished[-1].entities if finished else []}
        return SimpleNamespace(
            batch_id=batch.batch_id, status=batch.status, metadata=batch.metadata, current=current,
            progress=SimpleNamespace(percent_complete=100.0 * done / total, succeeded_items=done),
        )


_client: GraphitiZepClient | None = None
_client_lock = threading.Lock()


def get_graphiti_client() -> GraphitiZepClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = GraphitiZepClient()
        return _client
