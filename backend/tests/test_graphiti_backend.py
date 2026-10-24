"""The local Graphiti backend must accept the same ontology and paging calls as Zep Cloud."""

from types import SimpleNamespace
from typing import Optional

from pydantic import Field
from zep_cloud import EntityEdgeSourceTarget
from zep_cloud.external_clients.ontology import EdgeModel, EntityModel, EntityText

from app.utils.graphiti_zep import _WithRaw, graphiti_types, ontology_from_zep


def zep_entity(name, doc, **fields):
    attrs = {"__doc__": doc, "__annotations__": {}}
    for field_name, description in fields.items():
        attrs[field_name] = Field(description=description, default=None)
        attrs["__annotations__"][field_name] = Optional[EntityText]
    return type(name, (EntityModel,), attrs)


def zep_edge(name, doc):
    return type(name, (EdgeModel,), {"__doc__": doc, "__annotations__": {}})


def test_zep_ontology_becomes_graphiti_types():
    entities = {
        "TradingFirm": zep_entity("TradingFirm", "A trading desk.", strategy="How it trades"),
        "Venue": zep_entity("Venue", "A trading venue.", summary="Protected name in Graphiti"),
    }
    edges = {"COMPETES_WITH": (zep_edge("CompetesWith", "Firms compete."),
                               [EntityEdgeSourceTarget(source="TradingFirm", target="Venue")])}
    ontology = ontology_from_zep(entities, edges)
    assert ontology["entities"]["TradingFirm"] == {"description": "A trading desk.",
                                                    "fields": {"strategy": "How it trades"}}
    assert ontology["edges"]["COMPETES_WITH"]["source_targets"] == [["TradingFirm", "Venue"]]

    types = graphiti_types(ontology)
    assert set(types["entity_types"]) == {"TradingFirm", "Venue"}
    assert "strategy" in types["entity_types"]["TradingFirm"].model_fields
    # Graphiti owns "summary"; the attribute is renamed rather than rejected.
    assert set(types["entity_types"]["Venue"].model_fields) == {"entity_summary"}
    assert types["entity_types"]["TradingFirm"].__doc__ == "A trading desk."
    assert types["edge_type_map"] == {("TradingFirm", "Venue"): ["COMPETES_WITH"]}


def test_edges_without_source_targets_default_to_any_entity():
    ontology = ontology_from_zep({}, {"KNOWS": (zep_edge("Knows", "People know each other."), [])})
    assert graphiti_types(ontology)["edge_type_map"] == {("Entity", "Entity"): ["KNOWS"]}
    assert graphiti_types(None) == {}


def test_raw_paging_returns_a_cursor_only_for_full_pages():
    rows = [SimpleNamespace(uuid_=f"u{i}") for i in range(5)]
    calls = []

    def fetch(graph_id, limit, cursor):
        calls.append(cursor)
        start = 0 if cursor is None else int(cursor[1:]) + 1
        return rows[start:start + limit]

    pager = _WithRaw(fetch)
    first = pager.get_by_graph_id("g", limit=3)
    assert [r.uuid_ for r in first.data] == ["u0", "u1", "u2"]
    assert first.headers == {"zep-next-cursor": "u2"}
    last = pager.get_by_graph_id("g", limit=3, cursor="u2")
    assert [r.uuid_ for r in last.data] == ["u3", "u4"] and last.headers == {}


def test_malformed_relation_names_are_shown_as_relates_to():
    from app.utils.graphiti_zep import _relation_name

    assert _relation_name("COMPETES_WITH") == "COMPETES_WITH"
    assert _relation_name("MOCKS_OUT的机会和挑战") == "RELATES_TO"
    assert _relation_name("x" * 200) == "RELATES_TO"
    assert _relation_name(None) == "RELATES_TO"
